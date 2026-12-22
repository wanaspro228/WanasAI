from urllib.parse import urlencode
from app.config import settings
SCOPES=["openid","email","https://www.googleapis.com/auth/drive.metadata.readonly","https://www.googleapis.com/auth/gmail.readonly","https://www.googleapis.com/auth/calendar.events"]
def authorization_url(state):
    if not settings.google_client_id or not settings.google_redirect_uri: raise RuntimeError("Configure Google OAuth client and redirect URI")
    p={"client_id":settings.google_client_id,"redirect_uri":settings.google_redirect_uri,"response_type":"code","scope":" ".join(SCOPES),"access_type":"offline","include_granted_scopes":"true","prompt":"consent","state":state}
    return "https://accounts.google.com/o/oauth2/v2/auth?"+urlencode(p)
