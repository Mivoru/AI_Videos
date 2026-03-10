import os
import pickle
from datetime import datetime, timedelta
from typing import Optional

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

from db import get_db_connection

# If modifying these scopes, delete the file token.pickle.
SCOPES = [
    'https://www.googleapis.com/auth/youtube.upload',
    'https://www.googleapis.com/auth/yt-analytics.readonly'
]

class YouTubeManager:
    def __init__(self, client_secret_file: str = 'client_secret.json', token_file: str = 'token.pickle'):
        self.client_secret_file = client_secret_file
        self.token_file = token_file
        # Services will be initialized once when needed
        self._youtube_service = None
        self._analytics_service = None

    def get_authenticated_service(self, service_name: str, version: str):
        creds = None
        # The file token.pickle stores the user's access and refresh tokens, and is
        # created automatically when the authorization flow completes for the first
        # time.
        if os.path.exists(self.token_file):
            with open(self.token_file, 'rb') as token:
                creds = pickle.load(token)
                
        # If there are no (valid) credentials available, let the user log in.
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.client_secret_file, SCOPES)
                creds = flow.run_local_server(port=0)
                
            # Save the credentials for the next run
            with open(self.token_file, 'wb') as token:
                pickle.dump(creds, token)

        return build(service_name, version, credentials=creds)

    @property
    def youtube(self):
        if not self._youtube_service:
            self._youtube_service = self.get_authenticated_service('youtube', 'v3')
        return self._youtube_service

    @property
    def analytics(self):
        if not self._analytics_service:
            self._analytics_service = self.get_authenticated_service('youtubeAnalytics', 'v2')
        return self._analytics_service

    def upload_short(self, video_path: str, title: str, description: str, db_video_id: int) -> str:
        """
        Uploads a short to YouTube.
        Returns the new YouTube video ID.
        """
        body = {
            'snippet': {
                'title': title,
                'description': description,
                'categoryId': '22' # People & Blogs by default
            },
            'status': {
                'privacyStatus': 'unlisted',
                'selfDeclaredMadeForKids': False
            }
        }
        
        # Call the API's videos.insert method to create and upload the video.
        media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
        request = self.youtube.videos().insert(
            part=','.join(body.keys()),
            body=body,
            media_body=media
        )
        
        response = None
        try:
            print(f"Uploading file '{video_path}'...")
            while response is None:
                status, response = request.next_chunk()
                if status:
                    print(f"Uploaded {int(status.progress() * 100)}%.")
                    
            video_id = response.get('id')
            print(f"Video id '{video_id}' was successfully uploaded.")
            
            # Update database
            with get_db_connection() as conn:
                conn.execute(
                    "UPDATE videos SET status = 'uploaded', updated_at = CURRENT_TIMESTAMP WHERE id = ?", 
                    (db_video_id,)
                )
            
            return video_id
            
        except HttpError as e:
            print(f"An HTTP error {e.resp.status} occurred:\n{e.content}")
            raise

    def check_channel_health(self) -> bool:
        """
        Checks views for the last 48 hours. Returns True if views < 10 (shadowban risk).
        """
        try:
            # Get dates for exactly 48 hours ago to today
            today = datetime.now()
            start_date = (today - timedelta(days=2)).strftime('%Y-%m-%d')
            end_date = today.strftime('%Y-%m-%d')
            
            response = self.analytics.reports().query(
                ids='channel==MINE',
                startDate=start_date,
                endDate=end_date,
                metrics='views',
                dimensions='day'
            ).execute()
            
            total_views = 0
            # Result is like: {'rows': [['2024-03-01', 5], ['2024-03-02', 12]], ...}
            if 'rows' in response:
                for row in response['rows']:
                    total_views += int(row[1])
                    
            print(f"Total views for last 48 hours: {total_views}")
            
            # If less than 10 views in the last 48 hours, return True (shadowban flag)
            return total_views < 10
            
        except Exception as e:
            print(f"Failed to check channel health: {e}")
            # Err on the side of caution? Actually usually better to just log and assume false or re-raise
            # Returning True means shadowban detected - maybe safer to return False so we don't block uploads unexpectedly,
            # or raise the exception. I'll return False if it fails completely, but user wanted robust try/catch.
            return False

if __name__ == '__main__':
    # Test block for verifying OAuth2 workflow.
    print("Testing YouTube Authentication Flow...")
    try:
        manager = YouTubeManager()
        # Initializing the property will trigger the auth flow if token.pickle doesn't exist
        print("Checking/Acquiring YouTube Data API token...")
        youtube_svc = manager.youtube
        print("Success! token.pickle should be created/verified.")
        
        print("Testing channel health endpoints (analytics API)...")
        health = manager.check_channel_health()
        print(f"Channel shadowban risk detected: {health}")
        
    except FileNotFoundError as e:
        print(f"Error: Could not find client_secret.json. Make sure to download it from Google Cloud Console.\nDetails: {e}")
    except Exception as e:
        print(f"An error occurred during authentication testing: {e}")
