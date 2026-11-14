import json
import unittest

from drive_times import keys
from drive_times.core import ConfigError, KEY_ENV


class FakeSecrets:
    def __init__(self, secret):
        self.secret = secret
        self.asked = []

    def get_secret_value(self, SecretId):
        self.asked.append(SecretId)
        return {"SecretString": self.secret}


class FromEnv(unittest.TestCase):
    def test_reads_and_strips(self):
        self.assertEqual(keys.from_env({KEY_ENV: "  abc123  "}), "abc123")

    def test_missing_or_blank_is_a_config_error(self):
        for env in [{}, {KEY_ENV: ""}, {KEY_ENV: "   "}]:
            with self.assertRaises(ConfigError):
                keys.from_env(env)


class FromSecretsManager(unittest.TestCase):
    def test_plain_string_secret(self):
        client = FakeSecrets("abc123\n")
        self.assertEqual(keys.from_secrets_manager("drive/key", client=client), "abc123")
        self.assertEqual(client.asked, ["drive/key"])

    def test_json_secret_with_named_field(self):
        client = FakeSecrets(json.dumps({KEY_ENV: "abc123", "other": "x"}))
        self.assertEqual(keys.from_secrets_manager("drive/key", client=client), "abc123")

    def test_json_secret_without_the_field_is_a_config_error_and_does_not_echo_contents(self):
        client = FakeSecrets(json.dumps({"other": "s3cr3t-value"}))
        with self.assertRaises(ConfigError) as ctx:
            keys.from_secrets_manager("drive/key", client=client)
        self.assertNotIn("s3cr3t-value", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
