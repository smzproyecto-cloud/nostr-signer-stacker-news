"""Firmante NIP-46 para el inicio de sesión de Stacker News."""
import argparse
import getpass
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from nostr_sdk import (
    Event, EventBuilder, Keys, Kind, Nip44Version, PublicKey, Tag, Timestamp,
    nip04_decrypt, nip04_encrypt, nip44_decrypt, nip44_encrypt,
)
from websockets.sync.client import connect
from websockets.exceptions import WebSocketException

RPC_KIND = 24133
LOGIN_KIND = 27235
KEY_FILE = Path(__file__).resolve().with_name(".nostr-key")
DEFAULT_RELAY = "wss://relay.primal.net"


def signed_event(keys, kind, content, tags, created_at):
    return (
        EventBuilder(Kind(kind), content)
        .tags([Tag.parse(tag) for tag in tags])
        .custom_created_at(Timestamp.from_secs(created_at))
        .finalize(keys)
        .as_json()
    )


class Signer:
    def __init__(self, identity):
        self.identity = identity
        self.transport = Keys.generate()
        self.address = self.transport.public_key().to_hex()
        self.secret = secrets.token_urlsafe(24)
        self.client = None

    def uri(self, relay):
        return "bunker://" + self.address + "?" + urlencode({
            "relay": relay, "secret": self.secret,
        })

    def dispatch(self, sender, method, params):
        if method == "connect":
            # NDK 2.12.2 envía una cadena vacía si el enlace no incluye pubkey.
            if (len(params) < 2 or params[0] not in (self.address, "")
                    or not secrets.compare_digest(params[1].encode(), self.secret.encode())
                    or self.client not in (None, sender)):
                raise ValueError("invalid connection")
            self.client = sender
            return "ack"
        if sender != self.client:
            raise ValueError("client not connected")
        if method == "get_public_key":
            return self.identity.public_key().to_hex()
        if method == "ping":
            return "pong"
        if method == "sign_event" and len(params) == 1:
            event = json.loads(params[0])
            if not isinstance(event, dict) or event.get("kind") != LOGIN_KIND:
                raise ValueError("only login events (27235) are supported")
            created_at = event.get("created_at")
            if type(created_at) is not int or abs(time.time() - created_at) > 300:
                raise ValueError("login event timestamp is outside the allowed window")
            return signed_event(
                self.identity, LOGIN_KIND, event["content"], event["tags"], created_at,
            )
        raise ValueError("unsupported request")

    def respond(self, raw):
        try:
            event = json.loads(raw)
            if (event["kind"] != RPC_KIND or ["p", self.address] not in event["tags"]
                    or not Event.from_json(raw).verify()
                    or abs(time.time() - event["created_at"]) > 300):
                return None
            sender = event["pubkey"]
            peer = PublicKey.parse(sender)
            ciphertext = event["content"]
            legacy = "?iv=" in ciphertext
            key = self.transport.secret_key()
            decrypt = nip04_decrypt if legacy else nip44_decrypt
            request = json.loads(decrypt(key, peer, ciphertext))
            request_id = request["id"]
            method = request["method"]
            params = request["params"]
            if not isinstance(request_id, str) or not isinstance(method, str):
                return None
            if not isinstance(params, list) or not all(isinstance(p, str) for p in params):
                return None
        except Exception:
            # El relay puede entregar eventos ajenos, dañados o imposibles de descifrar.
            return None

        try:
            result = self.dispatch(sender, method, params)
            response = {"id": request_id, "result": result}
            print(f"Solicitud atendida: {method}", flush=True)
        except ValueError as error:
            response = {"id": request_id, "result": "", "error": str(error)}
        except Exception:
            response = {"id": request_id, "result": "", "error": "invalid event"}

        message = json.dumps(response)
        encrypted = (
            nip04_encrypt(key, peer, message) if legacy
            else nip44_encrypt(key, peer, message, Nip44Version.V2)
        )
        return json.loads(signed_event(
            self.transport, RPC_KIND, encrypted, [["p", sender]], int(time.time()),
        ))


def serve(signer, relay):
    with connect(relay, open_timeout=15, max_size=256 * 1024) as connection:
        subscription = ["REQ", "signer", {
            "kinds": [RPC_KIND], "#p": [signer.address], "since": int(time.time()) - 60,
        }]
        connection.send(json.dumps(subscription))
        print("Pega este enlace en Stacker News y deja esta terminal abierta:")
        print(signer.uri(relay), flush=True)
        for raw in connection:
            try:
                message = json.loads(raw)
            except (ValueError, TypeError):
                continue
            match message:
                case ["EVENT", "signer", dict() as event]:
                    response = signer.respond(json.dumps(event))
                    if response is not None:
                        connection.send(json.dumps(["EVENT", response]))
                case ["CLOSED", "signer", str() as reason]:
                    raise RuntimeError(f"El relay cerró la suscripción: {reason}")
                case ["OK", _, False, str() as reason]:
                    print(f"El relay rechazó la respuesta: {reason}", flush=True)
        raise RuntimeError("El relay cerró la conexión")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate", "import", "serve"])
    parser.add_argument("--relay", default=DEFAULT_RELAY)
    args = parser.parse_args()
    if args.action in ("generate", "import"):
        if KEY_FILE.exists():
            parser.error("Ya existe una identidad en .nostr-key.")
        keys = (Keys.generate() if args.action == "generate"
                else Keys.parse(getpass.getpass("Clave nsec o hexadecimal: ").strip()))
        with os.fdopen(os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(keys.secret_key().to_hex() + "\n")
        print("Identidad guardada. Clave pública:", keys.public_key().to_hex())
        return

    if not KEY_FILE.is_file():
        parser.error("Primero genera o importa una identidad.")
    address = urlsplit(args.relay)
    if address.scheme != "wss" or not address.hostname:
        parser.error("Indica un relay seguro wss://.")
    keys = Keys.parse(KEY_FILE.read_text(encoding="utf-8").strip())
    try:
        serve(Signer(keys), args.relay)
    except KeyboardInterrupt:
        print("\nFirmante detenido.")
    except (OSError, RuntimeError, WebSocketException) as error:
        parser.exit(1, f"Error de conexión: {error}\n")


if __name__ == "__main__":
    main()



