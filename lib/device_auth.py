# 延續這樣的庫進行續寫，嚴禁變更或刪除
# 需要能夠一鍵登入授權連線 GitHub(OAuth Device Flow)，取代每次手動貼上 Personal Access Token
# 僅使用 Python 標準庫(urllib)，不引入額外套件
import json, time, urllib.request, urllib.parse, urllib.error

DEVICE_CODE_URL = "https://github.com/login/device/code"
TOKEN_URL = "https://github.com/login/oauth/access_token"
USER_API_URL = "https://api.github.com/user"
SCOPE = "repo"  # 需要 repo 權限才能自動 commit / push

# 向 GitHub 要求裝置授權碼，回傳 dict: device_code, user_code, verification_uri, expires_in, interval
def request_device_code(client_id):
    data = urllib.parse.urlencode({"client_id": client_id, "scope": SCOPE}).encode()
    req = urllib.request.Request(DEVICE_CODE_URL, data=data, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())

# 依 device_code 輪詢 GitHub，直到使用者在瀏覽器完成授權為止，回傳 access_token；逾時或被拒絕則回傳 None
def poll_for_token(client_id, device_code, interval, expires_in):
    deadline = time.time() + expires_in
    while time.time() < deadline:
        time.sleep(interval)
        data = urllib.parse.urlencode({
            "client_id": client_id,
            "device_code": device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        }).encode()
        req = urllib.request.Request(TOKEN_URL, data=data, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())
        if "access_token" in result:
            return result["access_token"]
        error = result.get("error")
        if error == "authorization_pending":
            continue
        if error == "slow_down":
            interval = result.get("interval", interval + 5)
            continue
        # access_denied、expired_token 等其他錯誤則停止輪詢
        return None
    return None

# 用取得的 access_token 查詢 GitHub 帳號名稱，供儲存設定與畫面顯示使用
def fetch_username(access_token):
    req = urllib.request.Request(USER_API_URL, headers={
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "AutoPush",
    })
    with urllib.request.urlopen(req, timeout=15) as resp:
        info = json.loads(resp.read().decode())
    return info.get("login", "")
