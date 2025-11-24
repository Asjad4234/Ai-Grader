"""
OAuth authentication handler for Google Classroom and Drive APIs.
Handles token creation and refresh using readonly scopes.
"""

import os
import json
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Readonly scopes to prevent accidental deletion
SCOPES = [
    'https://www.googleapis.com/auth/classroom.student-submissions.students.readonly',
    'https://www.googleapis.com/auth/classroom.courses.readonly',  # Needed to verify course access
    'https://www.googleapis.com/auth/drive.readonly'
]

TOKEN_FILE = 'token.json'
CREDENTIALS_FILE = 'credentials.json'


def get_authenticated_service():
    """
    Authenticate and return Classroom and Drive service objects.
    
    Returns:
        tuple: (classroom_service, drive_service)
    """
    creds = None
    
    # Load existing token if available
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    
    # If there are no (valid) credentials available, let the user log in
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise FileNotFoundError(
                    f"{CREDENTIALS_FILE} not found. Please download it from "
                    "Google Cloud Console. See README.md for instructions."
                )
            
            flow = InstalledAppFlow.from_client_secrets_file(
                CREDENTIALS_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)
        
        # Save the credentials for the next run
        with open(TOKEN_FILE, 'w') as token:
            token.write(creds.to_json())
    
    # Build service objects
    classroom_service = build('classroom', 'v1', credentials=creds)
    drive_service = build('drive', 'v3', credentials=creds)
    
    return classroom_service, drive_service

