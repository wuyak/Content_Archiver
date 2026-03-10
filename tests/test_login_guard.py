# -*- coding: utf-8 -*-

import unittest
from typing import Optional

from login import is_logged_in


class _Counter:
    def __init__(self, value=0, error: Optional[Exception] = None):
        self.value = value
        self.error = error

    async def count(self):
        if self.error:
            raise self.error
        return self.value


class _FakePage:
    def __init__(
        self,
        *,
        url: str = "https://www.zhihu.com",
        closed: bool = False,
        password_count: int = 0,
        login_button_count: int = 0,
        api_result: Optional[dict] = None,
        placeholder_error: Optional[Exception] = None,
        role_error: Optional[Exception] = None,
        evaluate_error: Optional[Exception] = None,
    ):
        self.url = url
        self._closed = closed
        self._password_count = password_count
        self._login_button_count = login_button_count
        self._api_result = api_result if api_result is not None else {"id": "123"}
        self._placeholder_error = placeholder_error
        self._role_error = role_error
        self._evaluate_error = evaluate_error

    def is_closed(self):
        return self._closed

    def get_by_placeholder(self, _name):
        return _Counter(self._password_count, self._placeholder_error)

    def get_by_role(self, _role, name=None):
        return _Counter(self._login_button_count, self._role_error)

    async def evaluate(self, _script):
        if self._evaluate_error:
            raise self._evaluate_error
        return self._api_result


class LoginGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_closed_page_is_not_logged_in(self):
        self.assertFalse(await is_logged_in(_FakePage(closed=True)))

    async def test_api_error_is_not_logged_in(self):
        page = _FakePage(evaluate_error=RuntimeError("page closed"))
        self.assertFalse(await is_logged_in(page))

    async def test_login_button_means_not_logged_in(self):
        page = _FakePage(login_button_count=1)
        self.assertFalse(await is_logged_in(page))

    async def test_valid_api_means_logged_in(self):
        page = _FakePage(api_result={"id": "user-1"})
        self.assertTrue(await is_logged_in(page))

    async def test_valid_api_beats_login_like_url(self):
        page = _FakePage(url="https://www.zhihu.com/signin?next=%2F", api_result={"id": "user-1"})
        self.assertTrue(await is_logged_in(page))


if __name__ == "__main__":
    unittest.main()
