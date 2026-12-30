import hashlib
import hmac
import math
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode
import requests


class BingXError(RuntimeError):
    def __init__(self, code: Any, msg: str, path: str):
        self.code = code
        self.msg = msg
        self.path = path
        super().__init__(f"BingX API error {code}: {msg} ({path})")


class BingXClient:
    """BingX USDT-M Perpetual Swap REST client (VST Demo & Live)."""

    def __init__(self, api_key: str, secret_key: str, base_url: str,
                 recv_window_ms: int = 5000, timeout: int = 10):
        self.api_key = api_key
        self.secret_key = secret_key
        self.base_url = base_url.rstrip("/")
        self.recv_window_ms = recv_window_ms
        self.timeout = timeout
        self.session = requests.Session()
        if api_key:
            self.session.headers.update({"X-BX-APIKEY": api_key})

    def _sign(self, query_string: str) -> str:
        return hmac.new(
            self.secret_key.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None,
                 signed: bool = False) -> Dict[str, Any]:
        req_params: Dict[str, Any] = {}
        for k, v in (params or {}).items():
            if v is not None and v != "":
                req_params[k] = v
        if signed:
            if not self.api_key or not self.secret_key:
                raise BingXError("AUTH", "BINGX_API_KEY and BINGX_SECRET_KEY are required.", path)
            req_params["timestamp"] = int(time.time() * 1000)
            req_params["recvWindow"] = self.recv_window_ms
        query_string = urlencode(sorted(req_params.items(), key=lambda kv: kv[0]))
        if signed:
            sig = self._sign(query_string)
            url = f"{self.base_url}{path}?{query_string}&signature={sig}"
        elif query_string:
            url = f"{self.base_url}{path}?{query_string}"
        else:
            url = f"{self.base_url}{path}"
        resp = self.session.request(method=method.upper(), url=url, timeout=self.timeout)
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, dict) and payload.get("code", 0) != 0:
            raise BingXError(payload.get("code"), str(payload.get("msg", "")), path)
        return payload

    def get_contracts(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"symbol": symbol} if symbol else None
        data = self._request("GET", "/openApi/swap/v2/quote/contracts", params=params)
        rows = data.get("data", [])
        return rows if isinstance(rows, list) else []

    def get_klines(self, symbol: str, interval: str = "1m", limit: int = 320) -> List[Dict[str, Any]]:
        data = self._request("GET", "/openApi/swap/v3/quote/klines",
                             params={"symbol": symbol, "interval": interval, "limit": limit})
        rows = data.get("data", [])
        return rows if isinstance(rows, list) else []

    def get_balance(self, currency: str = "VST") -> Dict[str, Any]:
        data = self._request("GET", "/openApi/swap/v3/user/balance",
                             params={"currency": currency}, signed=True)
        rows = data.get("data", [])
        if isinstance(rows, dict):
            return rows
        for row in rows:
            if row.get("asset") == currency:
                return row
        return rows[0] if rows else {}

    def get_positions(self, symbol: str) -> List[Dict[str, Any]]:
        data = self._request("GET", "/openApi/swap/v2/user/positions",
                             params={"symbol": symbol}, signed=True)
        rows = data.get("data", [])
        return rows if isinstance(rows, list) else []

    def set_leverage(self, symbol: str, leverage: int, side: str = "BOTH") -> Dict[str, Any]:
        return self._request("POST", "/openApi/swap/v2/trade/leverage",
                             params={"symbol": symbol, "side": side, "leverage": leverage}, signed=True)

    def place_order(self, symbol: str, side: str, order_type: str, quantity: float,
                    position_side: str = "BOTH", price: Optional[float] = None,
                    stop_price: Optional[float] = None, reduce_only: bool = False,
                    working_type: str = "MARK_PRICE") -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "symbol": symbol, "side": side, "positionSide": position_side,
            "type": order_type, "quantity": quantity,
        }
        if price is not None:
            params["price"] = price
        if stop_price is not None:
            params["stopPrice"] = stop_price
            params["workingType"] = working_type
        if reduce_only:
            params["reduceOnly"] = "true"
        return self._request("POST", "/openApi/swap/v2/trade/order", params=params, signed=True)

    def cancel_all_orders(self, symbol: str) -> Dict[str, Any]:
        return self._request("DELETE", "/openApi/swap/v2/trade/allOpenOrders",
                             params={"symbol": symbol}, signed=True)


def floor_to_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    return math.floor(value / step) * step


def round_price(value: float, precision: int) -> float:
    return round(value, max(0, precision))
