import httpx


def call(url, token, session, method, path, **options):
    response = httpx.request(
        method,
        url.rstrip("/") + "/api/v1/" + path,
        headers={"Authorization": "Bearer " + token, "X-Session": session},
        timeout=35,
        trust_env=False,
        **options,
    )
    response.raise_for_status()
    return response.json() if response.content else None
