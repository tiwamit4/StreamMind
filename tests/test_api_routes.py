from StreamMind.main import app


def test_streaming_route_is_registered():
    paths = app.openapi()["paths"]

    assert "/ask/stream" in paths
    assert "post" in paths["/ask/stream"]


def test_streamlit_client_routes_are_registered():
    paths = app.openapi()["paths"]

    assert "patch" in paths["/settings"]
    assert "get" in paths["/sessions"]
    assert "post" in paths["/sessions/improve-titles"]
    assert "delete" in paths["/sessions/cleanup-empty"]
    assert "post" in paths["/history/{session_id}/regenerate/stream"]
    assert "patch" in paths["/history/{session_id}/messages/{message_id}/stream"]
    assert "get" in paths["/history/{session_id}/documents"]
    assert "post" in paths["/history/{session_id}/documents"]
    assert "delete" in paths["/history/{session_id}/documents"]
