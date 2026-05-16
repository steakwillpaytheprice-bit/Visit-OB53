# Free Fire Visit API — OB53

Send profile visits to any Free Fire player using your own account pool.

## Setup

```bash
pip install -r requirements.txt
```

## 1. Prepare your accounts

Put your account JSON files in this folder, then run:

```bash
python load_accounts.py success-MULTI.json accounts-pk-activated.json
```

This merges them into `accounts.json`. Both file formats are supported:

**Format A** (success-MULTI style)
```json
{ "uid": "4850607900", "password": "Biryano_BYSTARGMR_BKb1mrhs", "region": "PK", "status": "activated" }
```

**Format B** (accounts-pk-activated style)
```json
{ "uid": 4785177107, "password": "MG24_GAMER_KING_DHJP", "region": "PK", "activated_at": "2026-05-06 19:44:04" }
```

You can also use pre-generated token files alongside accounts:
- `token_PK.json` — PK tokens (original repo format)
- `token_br.json` — BR/US/SAC/NA tokens
- `token_bd.json` — IND/BD/SG tokens

## 2. Start the server

```bash
python app.py
```

Or with gunicorn for production:

```bash
gunicorn -w 4 -b 0.0.0.0:5090 app:app
```

## 3. Send visits

```
GET /<REGION>/<UID>
GET /<REGION>/<UID>?count=1000
```

Examples:
```
http://localhost:5090/PK/1234567890
http://localhost:5090/IND/9876543210?count=500
http://localhost:5090/BR/1111111111
```

Supported regions: `PK`, `IND`, `BD`, `SG`, `BR`, `US`, `SAC`, `NA`

Default visit count: **2000**

## 4. Response

```json
{
  "uid": 1234567890,
  "nickname": "PlayerName",
  "region": "PK",
  "level": 65,
  "likes": 12000,
  "success": 2000,
  "fail": 0
}
```

## How it works

1. On first request, `token_manager.py` reads your `accounts.json`
2. It authenticates each account with Free Fire's login API (`OB53`)
3. Bearer tokens are cached for 1 hour, then refreshed automatically
4. The visit engine sends requests in parallel batches of 300
5. It rotates across all available tokens round-robin

## Version

Game version header: `OB53` (latest as of May 2026)
