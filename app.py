import os
import aiohttp
import asyncio
import json
from flask import Flask, jsonify, request
from byte import encrypt_api, Encrypt_ID
from visit_count_pb2 import Info
from token_manager import get_tokens_for_region

app = Flask(__name__)


def get_url(region):
    region = region.upper()
    if region == "PK":
        return "https://clientbp.ggpolarbear.com/GetPlayerPersonalShow"
    elif region in {"BR", "US", "SAC", "NA"}:
        return "https://client.us.freefiremobile.com/GetPlayerPersonalShow"
    else:
        return "https://clientbp.ggblueshark.com/GetPlayerPersonalShow"


def parse_protobuf_response(response_data):
    try:
        info = Info()
        info.ParseFromString(response_data)
        return {
            "uid": info.AccountInfo.UID if info.AccountInfo.UID else 0,
            "nickname": info.AccountInfo.PlayerNickname if info.AccountInfo.PlayerNickname else "",
            "likes": info.AccountInfo.Likes if info.AccountInfo.Likes else 0,
            "region": info.AccountInfo.PlayerRegion if info.AccountInfo.PlayerRegion else "",
            "level": info.AccountInfo.Levels if info.AccountInfo.Levels else 0,
        }
    except Exception as e:
        app.logger.error(f"Protobuf parse error: {e}")
        return None


async def send_visit(session, url, token, data):
    host = url.replace("https://", "").split("/")[0]
    headers = {
        "ReleaseVersion": "OB53",
        "X-GA": "v1 1",
        "Authorization": f"Bearer {token}",
        "Host": host,
        "Content-Type": "application/octet-stream",
    }
    try:
        async with session.post(url, headers=headers, data=data, ssl=False) as resp:
            if resp.status == 200:
                body = await resp.read()
                return True, body
            return False, None
    except Exception:
        return False, None


async def run_visits(tokens, uid, region, target=2000):
    url = get_url(region)
    connector = aiohttp.TCPConnector(limit=0, force_close=True)
    total_success = 0
    total_sent = 0
    first_response = None
    player_info = None

    async with aiohttp.ClientSession(connector=connector) as session:
        encrypted = encrypt_api("08" + Encrypt_ID(str(uid)) + "1801")
        data = bytes.fromhex(encrypted)

        while total_success < target and tokens:
            batch = min(target - total_success, 300)
            tasks = [
                asyncio.create_task(
                    send_visit(session, url, tokens[(total_sent + i) % len(tokens)], data)
                )
                for i in range(batch)
            ]
            results = await asyncio.gather(*tasks)

            if first_response is None:
                for ok, resp_data in results:
                    if ok and resp_data:
                        first_response = resp_data
                        player_info = parse_protobuf_response(resp_data)
                        break

            successes = sum(1 for ok, _ in results if ok)
            total_success += successes
            total_sent += batch

    return total_success, total_sent, player_info


@app.route("/<string:region>/<int:uid>", methods=["GET"])
def visit_endpoint(region, uid):
    region = region.upper()
    target = int(request.args.get("count", 2000))

    tokens = get_tokens_for_region(region)
    if not tokens:
        return jsonify({"error": "No tokens available for this region. Check your accounts file."}), 503

    total_success, total_sent, player_info = asyncio.run(
        run_visits(tokens, uid, region, target=target)
    )

    if player_info:
        return jsonify({
            "uid": player_info.get("uid", uid),
            "nickname": player_info.get("nickname", ""),
            "region": player_info.get("region", region),
            "level": player_info.get("level", 0),
            "likes": player_info.get("likes", 0),
            "success": total_success,
            "fail": total_sent - total_success,
        }), 200

    return jsonify({
        "uid": uid,
        "region": region,
        "success": total_success,
        "fail": total_sent - total_success,
        "note": "Could not decode player info from response",
    }), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "version": "OB53"}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5090))
    app.run(host="0.0.0.0", port=port, debug=False)
