import auth
import urllib.request
import urllib.error

# Change token lifetime only in this test process
auth.ACCESS_TOKEN_EXPIRE_MINUTES = -5

# Generate an already expired token
token = auth.create_access_token(
    user_id="FCDS20260001",
    role="student"
)

url = (
    "http://127.0.0.1:8001/students/"
    "FCDS20260001/recommendations?top_n=6"
)

request = urllib.request.Request(
    url,
    headers={"Authorization": f"Bearer {token}"}
)

try:
    with urllib.request.urlopen(request, timeout=10) as response:
        print("Status:", response.status)
        print("FAIL: Expired token was accepted")

except urllib.error.HTTPError as error:
    print("Status:", error.code)
    print("Response:", error.read().decode())

    if error.code == 401:
        print("PASS: Expired token was rejected")
    else:
        print("FAIL: Unexpected status code")