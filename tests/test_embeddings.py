import httpx

from genai.embeddings.ollama import embed_texts


def test_embed_texts(monkeypatch):

    def mock_post(url, json, timeout):

        assert url.endswith("/api/embed")

        assert json["input"] == [
            "clustering: VPN installation",
            "clustering: VPN configuration"
        ]

        assert json["truncate"] is False

        return httpx.Response(
            200,
            json={
                "embeddings": [
                    [1.0, 0.0],
                    [0.8, 0.2]
                ]
            },
            request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", mock_post)

    result = embed_texts(
        ["VPN installation", "VPN configuration"],
        task="clustering"
    )

    assert len(result) == 2
    assert result[0] == [1.0, 0.0]
    assert result[1] == [0.8, 0.2]