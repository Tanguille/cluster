#!/usr/bin/env bash
# Sign Hermes' google-digest sidecar in to Google (read-only Gmail + Calendar) and write the token straight
# into its SOPS Secret: the plaintext only ever lives in this process, never on disk or the Hermes volume.
#   scripts/hermes-google-auth.sh [client_secret.json]
# Without an argument it reuses the OAuth client already in the Secret. Commit and push the result;
# reloader restarts Hermes with the new token.
set -euo pipefail
repo=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
exec uv run --quiet --no-project --with google-auth-oauthlib python - "$repo" "${1:-}" <<'EOF'
import json
import os
import subprocess
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

repo, client_file = sys.argv[1:3]
out = "kubernetes/apps/ai/hermes/app/secret.sops.yaml"
# The digest lists events on the primary calendar. Gmail search still requires gmail.readonly.
scopes = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/calendar.events.owned.readonly"]

def decrypt(path):
    return subprocess.run(["sops", "--decrypt", path], cwd=repo, check=True,
                          capture_output=True, text=True).stdout


def existing_token():
    plain = decrypt(out)
    return subprocess.run(
        ["yq", "eval-all", 'select(.metadata.name == "hermes-google")'
         ' | .stringData."token.json"', "-"],
        input=plain, check=True, capture_output=True, text=True).stdout.strip()


if client_file:
    client = json.load(open(client_file))
elif os.path.exists(f"{repo}/{out}"):
    old = json.loads(existing_token())
    client = {"installed": {k: old[k] for k in ("client_id", "client_secret", "token_uri")} | {
        "auth_uri": "https://accounts.google.com/o/oauth2/auth"}}
else:
    raise SystemExit(f"{out} missing and no client_secret.json given")

# prompt=consent makes Google return a refresh token even when this client was approved before.
creds = InstalledAppFlow.from_client_config(client, scopes).run_local_server(port=0, prompt="consent")
# The sidecar mints its own access tokens from the refresh token, so the short-lived one is left out.
token = creds.to_json(strip=["token", "expiry"])
if os.path.exists(f"{repo}/{out}"):
    # Update only hermes-google in the decrypted file; every other document
    # (e.g. hermes-managed-env) must survive re-encryption intact.
    updated = subprocess.run(
        ["yq", "eval-all",
         'if .metadata.name == "hermes-google"'
         ' then .stringData."token.json" = strenv(HERMES_TOKEN_JSON) else . end', "-"],
        input=decrypt(out), env={**os.environ, "HERMES_TOKEN_JSON": token},
        check=True, capture_output=True, text=True).stdout
    plain = updated
else:
    secret = {"apiVersion": "v1", "kind": "Secret",
              "metadata": {"name": "hermes-google", "namespace": "ai"},
              "stringData": {"token.json": token}}
    plain = json.dumps(secret)
enc = subprocess.run(
    ["sops", "--encrypt", "--filename-override", out, "/dev/stdin"],
    cwd=repo, input=plain, check=True, capture_output=True, text=True).stdout
open(f"{repo}/{out}", "w").write(enc)
print(f"wrote {out}: commit and push it")
EOF
