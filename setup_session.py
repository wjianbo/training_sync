"""Authenticate locally and seed an encrypted session in a private GitHub repo."""
import argparse
import base64
import getpass
import json
import logging
import os
import re
import subprocess
import sys
from cryptography.fernet import Fernet
from garmin_session import encrypt_token

def gh(*args, payload=None):
    return subprocess.run(["gh", *args], input=payload, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout

def check_private(repo):
    info = json.loads(gh("repo", "view", repo, "--json", "nameWithOwner,isPrivate"))
    if not info["isPrivate"] or info["nameWithOwner"].lower() != repo.lower():
        raise ValueError("Destination must be private")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--code-repo", required=True)
    p.add_argument("--data-repo", required=True)
    args = p.parse_args()
    stage = "preflight"
    try:
        for repo in (args.code_repo, args.data_repo):
            if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
                raise ValueError("Invalid repository name")
        if args.code_repo.lower() == args.data_repo.lower():
            raise ValueError("Repositories must differ")
        check_private(args.data_repo)
        gh("repo", "view", args.code_repo, "--json", "nameWithOwner")
        # Read only metadata for existing session; directory listing does not
        # retrieve the credential ciphertext itself.
        endpoint = f"repos/{args.data_repo}/contents"
        root = json.loads(gh("api", endpoint+"?ref=main"))
        paths = {entry["name"]: entry["type"] for entry in root}
        sha = None
        if "state" in paths:
            entries = json.loads(gh("api", endpoint+"/state?ref=main"))
            sha = next((entry["sha"] for entry in entries
                        if entry["name"] == "garmin_session.enc"), None)

        stage = "local_authentication"
        logging.disable(logging.CRITICAL)
        from garminconnect import Garmin
        email = getpass.getpass("Garmin email: ")
        password = getpass.getpass("Garmin password: ")
        client = Garmin(email, password, prompt_mfa=lambda: getpass.getpass("Garmin MFA code: "),
                        retry_attempts=0)
        del password
        os.environ.pop("GARMINTOKENS", None)
        client.login()
        key = Fernet.generate_key()
        ciphertext = encrypt_token(client.client.dumps(), key)

        stage = "private_state"
        check_private(args.data_repo)
        body = {"message": "Initialize encrypted Garmin session", "branch": "main",
                "content": base64.b64encode(ciphertext).decode()}
        if sha:
            body["sha"] = sha
        gh("api", "--method", "PUT", endpoint+"/state/garmin_session.enc",
           "--input", "-", payload=json.dumps(body).encode())

        stage = "actions_secret"
        gh("secret", "set", "GARMIN_SESSION_KEY", "--repo", args.code_repo, payload=key)
    except Exception as error:
        print(f"Setup failed at {stage} ({type(error).__name__}). "
              "Keep scheduled runs paused. If rate-limited, wait before retrying.",
              file=sys.stderr)
        return 1
    print("Encrypted session committed to private repository and Actions secret set.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
