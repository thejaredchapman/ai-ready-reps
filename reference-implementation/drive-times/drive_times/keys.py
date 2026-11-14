"""Load the Google Maps key on the tool side. The key is never given to the model."""
import json
import os

from .core import KEY_ENV, ConfigError


def from_env(environ=None):
    source = os.environ if environ is None else environ
    key = (source.get(KEY_ENV) or "").strip()
    if not key:
        raise ConfigError("set %s, or load the key from AWS Secrets Manager" % KEY_ENV)
    return key


def from_secrets_manager(secret_id, client=None):
    """Read the key from AWS Secrets Manager. The secret can be the bare key or JSON with a GOOGLE_MAPS_API_KEY field."""
    if client is None:
        import boto3  # imported only here, so the rest of the package needs no AWS SDK
        client = boto3.client("secretsmanager")
    value = client.get_secret_value(SecretId=secret_id)["SecretString"]
    try:
        data = json.loads(value)
    except ValueError:
        return value.strip()
    if isinstance(data, dict):
        key = data.get(KEY_ENV)
        if not key:
            raise ConfigError("the secret has no %s field" % KEY_ENV)
        return str(key).strip()
    return value.strip()
