import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from pydantic import SecretStr

from app.core.security import require_api_access


class ApiAccessTests(unittest.TestCase):
    @patch("app.core.security.settings")
    def test_loopback_is_allowed_without_key(self, mocked_settings) -> None:
        mocked_settings.app_api_key = None
        request = Mock()
        request.client.host = "127.0.0.1"
        require_api_access(request, x_api_key=None)

    @patch("app.core.security.settings")
    def test_non_loopback_requires_configured_key(self, mocked_settings) -> None:
        mocked_settings.app_api_key = None
        request = Mock()
        request.client.host = "192.168.1.25"
        with self.assertRaises(HTTPException) as caught:
            require_api_access(request, x_api_key=None)
        self.assertEqual(caught.exception.status_code, 403)

    @patch("app.core.security.settings")
    def test_configured_key_rejects_missing_header(self, mocked_settings) -> None:
        mocked_settings.app_api_key = SecretStr("secret-value")
        request = Mock()
        request.client.host = "127.0.0.1"
        with self.assertRaises(HTTPException) as caught:
            require_api_access(request, x_api_key=None)
        self.assertEqual(caught.exception.status_code, 401)

    @patch("app.core.security.settings")
    def test_configured_key_accepts_matching_header(self, mocked_settings) -> None:
        mocked_settings.app_api_key = SecretStr("secret-value")
        request = Mock()
        request.client.host = "192.168.1.25"
        require_api_access(request, x_api_key="secret-value")


if __name__ == "__main__":
    unittest.main()
