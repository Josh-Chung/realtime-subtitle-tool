"""Microsoft Translator, the free default (TR4).

One request per final to the Text Translation API, version 2026-06-06, the
latest generally available one (Microsoft's text-translation overview and its
translate page, both read 2026-12-10; the translate page was updated
2026-11-24):

- POST {endpoint}/translate?api-version=2026-06-06, the global endpoint
  https://api.cognitive.microsofttranslator.com;
- the key in Ocp-Apim-Subscription-Key; Ocp-Apim-Subscription-Region only
  for a regional resource (optional for a Global one, per the authentication
  page);
- body {"inputs": [{"text", "language", "targets": [{"language"}]}]}, reply
  {"value": [{"translations": [{"text", "language"}]}]};
- the X-metered-usage header: "the number of characters for which the user
  is charged";
- language codes "en" and "zh-Hans" (language-support page);
- errors {"error": {"code", "message"}}: 403001 the free quota is used up,
  401000 missing or invalid credentials, 429000-429002 request limits, 503
  retry (status-response-codes page).

Only the final's text and its two languages are sent (B1); the context is
for the AI connectors.

An idle connection is kept open for KEEP_ALIVE_SECONDS. httpx2's default
(2.18.1: Limits.keepalive_expiry 5.0, read from the installed package
2026-12-14) closed it in ordinary pauses between finals, and opening a new
one cost 1.5-2 s from the builder's PC in the daytime, through the proxy set
in its Windows settings, against 0.27 s on an open one (docs/test_report.md,
the endurance rerun). A connection the
server has closed meanwhile is noticed and replaced before it is used
(httpcore2's idle check), so a long keep-alive costs no more than a new
connection.

Lookups (#7) come minutes apart, so for a while after one the lookup flow
keeps the connection open with warm(): GET {endpoint}/languages?api-version=
3.0&scope=translation, which "Authentication isn't required" for, and whose
ETag sent back in If-None-Match gets "status code 304 and an empty response
body" (Microsoft's languages page, updated 2026-12-16, read 2026-12-19). It
goes without the key, so it cannot touch the user's quota, which the page
does not mention; the key therefore travels with each translation request
instead of with the client. connections counts the connections opened, from
the HTTP library's trace, so the lookup log can tell one held open from a
new one.
"""

import json

import httpx2

from realtime_subtitles.translation.provider import (KeyRejected, ProviderError, ProviderReply, QuotaExceeded,
                                                     RateLimited, Refused, TranslationRequest)

ENDPOINT = "https://api.cognitive.microsofttranslator.com"
API_VERSION = "2026-06-06"
LANGUAGES_API_VERSION = "3.0"  # the languages method's only version (its page, read 2026-12-19)
LANGUAGE_CODES = {"en": "en", "zh": "zh-Hans"}
FREE_QUOTA_USED_UP = 403001
KEEP_ALIVE_SECONDS = 120.0  # a pause in speech this long still finds the connection open (see above)


class MicrosoftTranslator:
    name = "microsoft"
    label = "Microsoft Translator"

    def __init__(self, key: str, region: str = "", endpoint: str = ENDPOINT):
        self._headers = {"Ocp-Apim-Subscription-Key": key}  # on each translation, never on a warm-up
        if region:
            self._headers["Ocp-Apim-Subscription-Region"] = region
        limits = httpx2.Limits(max_connections=100, max_keepalive_connections=20,  # httpx2's own defaults
                               keepalive_expiry=KEEP_ALIVE_SECONDS)
        self._client = httpx2.Client(base_url=endpoint, limits=limits)
        self._etag = ""
        self.connections = 0  # opened so far, through a proxy or not

    def translate(self, request: TranslationRequest, timeout: float) -> ProviderReply:
        body = {"inputs": [{"text": request.text, "language": LANGUAGE_CODES[request.source],
                            "targets": [{"language": LANGUAGE_CODES[request.target]}]}]}
        try:
            response = self._client.post("/translate", params={"api-version": API_VERSION}, json=body,
                                         headers=self._headers, timeout=timeout,
                                         extensions={"trace": self._count_connections})
        except httpx2.TransportError as failed:  # a timeout, a refused or lost connection
            raise ProviderError(type(failed).__name__) from None
        if response.status_code != 200:
            raise _failure(response)
        try:
            text = response.json()["value"][0]["translations"][0]["text"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("unreadable reply") from None
        if not text:
            raise Refused("empty translation")
        metered = response.headers.get("X-metered-usage", "")
        return ProviderReply(text, characters=int(metered) if metered.isdigit() else len(request.text))

    def warm(self, timeout: float) -> bool:
        """Keep the connection open with a request that carries no key and no text; says whether an answer came."""
        headers = {"If-None-Match": self._etag} if self._etag else {}
        try:
            response = self._client.get("/languages", params={"api-version": LANGUAGES_API_VERSION,
                                                              "scope": "translation"}, headers=headers, timeout=timeout,
                                        extensions={"trace": self._count_connections})
        except httpx2.TransportError:
            return False
        self._etag = response.headers.get("ETag", self._etag)
        return True

    def _count_connections(self, event: str, info: dict) -> None:
        if event == "connection.connect_tcp.complete":
            self.connections += 1

    def close(self) -> None:
        self._client.close()


def _failure(response: httpx2.Response) -> ProviderError:
    """The kind of failure an error answer is; its message holds codes only, never text or the key."""
    status = response.status_code
    try:
        code = json.loads(response.content)["error"]["code"]
    except (ValueError, KeyError, TypeError):
        code = status
    if status == 403 and code == FREE_QUOTA_USED_UP:
        return QuotaExceeded(str(code))
    if status in (401, 403):
        return KeyRejected(str(code))
    if status == 429:
        wait = response.headers.get("Retry-After", "")
        return RateLimited(float(wait) if wait.replace(".", "", 1).isdigit() else None)
    if 400 <= status < 500 and status != 408:
        return Refused(str(code))  # this request is wrong as it is: another attempt would fail the same way
    return ProviderError(str(code))  # 408, 5xx: worth another attempt
