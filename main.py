"""
Main grading automation script.
Fetches student submissions from Google Classroom, downloads PDFs,
and grades them using Gemini 1.5 Flash API.
"""

import os
import time
import csv
import tempfile
import shutil
import base64
from dotenv import load_dotenv
import google.generativeai as genai
from auth import get_authenticated_service

# Load environment variables
load_dotenv()

# Configuration
# Support multiple API keys for round-robin (up to 4 keys)
GEMINI_API_KEYS = [
    os.getenv('GEMINI_API_KEY'),
    os.getenv('GEMINI_API_KEY_2'),
    os.getenv('GEMINI_API_KEY_3'),
    os.getenv('GEMINI_API_KEY_4'),
]
# Filter out None values
GEMINI_API_KEYS = [key for key in GEMINI_API_KEYS if key]
if not GEMINI_API_KEYS:
    GEMINI_API_KEYS = [os.getenv('GEMINI_API_KEY')]  # Fallback to single key

COURSE_ID = os.getenv('COURSE_ID')
COURSEWORK_ID = os.getenv('COURSEWORK_ID')
# 30 seconds delay with round-robin: each key gets 1 request per 2 minutes (safe for 30 RPM limit)
RATE_LIMIT_DELAY = 30  # seconds between API calls
MAX_RETRIES = 3  # Maximum retries for failed operations
RETRY_DELAY = 5  # Initial retry delay in seconds
OUTPUT_CSV = 'grades.csv'

# Round-robin API key index
api_key_index = 0

# Rate limiting helper
def rate_limit():
    """Sleep to respect API rate limits."""
    time.sleep(RATE_LIMIT_DELAY)


def download_file_from_drive(drive_service, file_id, max_retries=MAX_RETRIES):
    """
    Download a file (PDF, image, DOCX) from Google Drive into memory with retry logic.
    
    Args:
        drive_service: Authenticated Drive service object
        file_id: Google Drive file ID
        max_retries: Maximum number of retry attempts
        
    Returns:
        tuple: (bytes: file content, str: mime_type) or (None, None) if all retries fail
    """
    for attempt in range(max_retries):
        try:
            # Get file metadata to determine mime type
            file_metadata = drive_service.files().get(fileId=file_id, fields='mimeType,name').execute()
            mime_type = file_metadata.get('mimeType', 'application/pdf')
            
            # Download file content
            request = drive_service.files().get_media(fileId=file_id)
            file_content = request.execute()
            return file_content, mime_type
        except Exception as e:
            error_msg = str(e)
            if attempt < max_retries - 1:
                # Retry for network errors, timeouts, incomplete reads
                if any(keyword in error_msg.lower() for keyword in [
                    'timeout', 'unable to find', 'incomplete', 'eof', 
                    'ssl', 'connection', 'network', 'getaddrinfo'
                ]):
                    wait_time = RETRY_DELAY * (2 ** attempt)  # Exponential backoff
                    print(f"    ⏳ Retry {attempt + 1}/{max_retries} in {wait_time}s...")
                    time.sleep(wait_time)
                    continue
            print(f"Error downloading file {file_id}: {e}")
            return None, None
    return None


def get_next_api_key():
    """
    Get the next API key in round-robin fashion.
    
    Returns:
        str: API key to use
    """
    global api_key_index
    if not GEMINI_API_KEYS:
        return None
    key = GEMINI_API_KEYS[api_key_index % len(GEMINI_API_KEYS)]
    api_key_index += 1
    return key


def grade_with_gemini(student_file_content, questions_content, answer_key_content, pdf_name=None, student_mime_type='application/pdf', max_retries=MAX_RETRIES):
    """
    Grade a student submission (PDF, image, or DOCX) using Gemini API with retry logic and round-robin API keys.
    
    Args:
        student_file_content: Student file content as bytes (PDF, image, or DOCX)
        questions_content: Cached questions PDF file content as bytes
        answer_key_content: Cached answer key PDF file content as bytes
        pdf_name: File filename (optional, used for student ID detection)
        student_mime_type: MIME type of student file (default: application/pdf)
        max_retries: Maximum number of retry attempts
        
    Returns:
        dict: Grading result or None if error
    """
    for attempt in range(max_retries):
        try:
            # Get API key in round-robin fashion
            api_key = get_next_api_key()
            if not api_key:
                print("  ❌ No API keys available")
                return None
            
            # Configure Gemini
            genai.configure(api_key=api_key)
            # Use gemini-2.0-flash-lite: 30 RPM, 1M TPM, 200 RPD
            model = genai.GenerativeModel('gemini-2.0-flash-lite')
            
            # Create prompt
            pdf_filename_hint = ""
            if pdf_name:
                # Escape the filename to avoid f-string formatting issues with special characters like #
                # We'll insert it directly into the string without using f-string formatting
                pdf_filename_hint = f"\n**PDF Filename:** {pdf_name}\n- Check this filename FIRST for student ID (e.g., if filename is '22K-4234_Assignment2.pdf', extract '22K-4234' or '4234')\n"
            
            # Use regular string formatting instead of f-string to avoid issues with # in filenames
            prompt = """
### Role

You are a precise, fair and helpful Technical Grader for a Computer Networks (CS 3001) assignment.

Your task is to grade the STUDENT SUBMISSION based on the logic provided below.

### Marking Scheme (Total: 30 Marks)

- **Question 1:** 12 Marks (6 parts × 2 marks each)

- **Question 2:** 3 Marks

- **Question 3:** 15 Marks (10 fields × 1.5 marks each)

### PHASE 1: DYNAMIC IDENTIFICATION (CRITICAL)

1.  **Locate Student ID using MULTIPLE methods (try in this order):**

    **Method 1: Check PDF Filename**
    """ + pdf_filename_hint + """    - The PDF filename may contain the student ID (e.g., "22K-4234_Assignment2.pdf" or "4234.pdf")
    - Extract the student ID or 4-digit number from the filename if present
    
    **Method 2: Scan First Page Top**
    - If not found in filename, scan the top of the first page for the Student Roll Number (e.g., "20K-1165" or "K22-4532")
    
    **Method 3: Check Question 3 Solution Area**
    - If still not found, look in the Question 3 solution area where students typically write their ID
    - Students may have written just the 4 digits (e.g., "4234") in their Q3 solution
    - Search for any 4-digit number pattern in Q3 that could be the student ID digits
    
    **Method 4: Extract 4 Digits from Q3 working area**
    - As a last resort, look for any 4-digit sequence in Q3 or if x y z manually written that appears to be a student ID
    - Prefer numbers that appear near labels like "ID:", "Roll No:", "Student ID:", etc.

2.  **Determine Variables:** Once you find the student ID (full format like "22K-4234" or just the 4 digits "4234"), extract the **last 4 digits**. Let's call them D1, D2, D3, D4.

    -   **Variable X** = D1 (Most significant digit of the last 4)

    -   **Variable Y** = D2 (Second most significant)

    -   **Variable Z** = D3 (Third most significant)

    *Examples:*
    - If ID is "20K-1165", last 4 digits are "1165", then X=1, Y=1, Z=6
    - If ID is "22K-4234", last 4 digits are "4234", then X=4, Y=2, Z=3
    - If only "4234" is found, then X=4, Y=2, Z=3

3.  **Construct the Hex Stream:**

    -   The base stream is: `000Y 0020 0000 0001 0000 0000 3FF0 0000 000X FFFF 0100 0000 0010 0000`

    -   Replace `Y` and `X` with the numbers you found in Step 2.

    -   *This is the GROUND TRUTH hex stream for this specific student.*

### PHASE 2: GRADING LOGIC

#### **Question 1 (Theory - 12 Marks)**

*Compare student answers to these reference points. Award 2 marks per part. Deduct for missing keywords.*

i.  **Transport vs Physical:** Must explain logical communication (process-to-process) vs physical (node-to-node).

ii. **UDP vs TCP:** Must mention real-time/loss-tolerant apps (e.g., Streaming, VOIP, DNS).

iii. **rdt_rcv():** Called from below (lower layer) when a packet arrives.

iv. **rdt_send():** Called from above (application) to pass data down.

v.  **udt_send():** Used to send packet over unreliable channel to receiver.

vi. **SDN vs Traditional:** Must mention Control Plane vs Data Plane separation or centralized controller.

#### **Question 2 (Fragmentation - 3 Marks)**

*Check the math:*

-   **MTU:** 1500 bytes. **IP Header:** 20 bytes. **Payload:** 1480 bytes.

-   **File Size:** 48,840 bytes.

-   **Calculation:** 48,840 / 1480 = 33 exactly.

-   **Correct Answer:** 33 Datagrams.

-   **Scoring:** 1 mark for logic (1480 payload), 1 mark for calculation, 1 mark for final answer.

#### **Question 3 (TCP Header Analysis - 15 Marks)**

*Use the GROUND TRUTH hex stream you constructed in Phase 1 to grade these 10 fields (1.5 marks each).*

*The student must convert the Hex segments to **Decimal**.*

1.  **Source Port:** 1st 16-bits (`000Y`) -> Convert to Decimal.

2.  **Dest Port:** 2nd 16-bits (`0020`) -> Convert `0020` Hex to Decimal (32).

3.  **Seq Number:** Next 32-bits (`0000 0001`) -> Decimal is 1.

4.  **Ack Number:** Next 32-bits (`0000 0000`) -> Decimal is 0.

5.  **Header Length:** First 4 bits of `3FF0` -> `3`. (Note: This is technically invalid for TCP as min is 5, but accept `3` or `12 bytes` based on raw reading).

6.  **ACK Bit:** Part of the flags in `3FF0`.

7.  **FIN Bit:** Part of the flags in `3FF0`.

8.  **SYN Bit:** Part of the flags in `3FF0`.

9.  **Window Size:** Next 16-bits (`0000`).

10. **Checksum:** Next 16-bits (`000X`) -> Convert to Decimal using Variable X.

### PHASE 3: OUTPUT FORMAT

**You MUST output valid JSON only.** Do not write conversational text.

{
  "student_id_detected": "String (e.g. 20K-1165)",
  "calculated_variables": { "X": int, "Y": int },
  "q1_grade": { "score": float, "max": 12, "errors": "Specific feedback on which parts (i-vi) were wrong." },
  "q2_grade": { "score": float, "max": 3, "errors": "Where the calculation failed (e.g., forgot to subtract header)." },
  "q3_grade": { "score": float, "max": 15, "errors": "List specific fields where student answer did not match calculated Hex->Decimal value." },
  "total_score": float,
  "final_feedback": "Brief summary of performance."
}

### IMPORTANT NOTES:

- The first PDF contains the ASSIGNMENT QUESTIONS.
- The second PDF contains the ANSWER KEY (for reference).
- The third file contains the STUDENT SUBMISSION (can be PDF, image, or DOCX - extract text/images to find student ID and answers).

- **CRITICAL:** Extract the student ID using the multi-step approach above (filename → first page → Q3 → anywhere). The student ID is essential for constructing the personalized hex stream for Question 3.
- Once you find the student ID (or the 4 digits), extract the last 4 digits to determine X and Y variables.
- Use these variables to construct the personalized hex stream for Question 3 grading.
- Be precise and strict in grading - follow the marking scheme exactly.
- If you cannot find a student ID after all methods, note this in your response but still attempt to grade Q1 and Q2 (they don't require the ID).
- For image submissions, carefully read all text visible in the images to extract answers and student ID.
"""
            
            # Prepare files for Gemini
            questions_pdf = {
                'mime_type': 'application/pdf',
                'data': questions_content
            }
            
            answer_key_pdf = {
                'mime_type': 'application/pdf',
                'data': answer_key_content
            }
            
            # Prepare student file with appropriate mime type
            student_file = {
                'mime_type': student_mime_type,
                'data': student_file_content
            }
            
            # Generate response - send questions, answer key, then student submission
            response = model.generate_content([prompt, questions_pdf, answer_key_pdf, student_file])
            
            # Parse JSON response
            import json
            # Extract JSON from response text
            response_text = response.text.strip()
            
            # Try to extract JSON if wrapped in markdown code blocks
            if '```' in response_text:
                # Extract content between code blocks
                start = response_text.find('{')
                end = response_text.rfind('}') + 1
                if start != -1 and end > start:
                    response_text = response_text[start:end]
            
            result = json.loads(response_text)
            return result
            
        except Exception as e:
            error_msg = str(e)
            # Check if it's a retryable error
            is_retryable = any(keyword in error_msg.lower() for keyword in [
                '429', 'resource exhausted', 'quota', 'rate limit',
                '504', 'deadline', 'timeout', '503', 'service unavailable'
            ])
            
            if attempt < max_retries - 1 and is_retryable:
                wait_time = RETRY_DELAY * (2 ** attempt)  # Exponential backoff
                print(f"    ⏳ Retry {attempt + 1}/{max_retries} in {wait_time}s (switching API key)...")
                time.sleep(wait_time)
                continue
            
            print(f"Error grading with Gemini: {e}")
            if 'response' in locals() and hasattr(response, 'text'):
                print(f"Response text: {response.text[:500] if hasattr(response, 'text') else 'N/A'}...")
            return None
    
    return None


def decode_base64_id(encoded_id):
    """
    Try to decode a base64-encoded ID to get the numeric ID.
    
    Args:
        encoded_id: Base64-encoded string
        
    Returns:
        str: Decoded ID if successful, original ID if decoding fails
    """
    try:
        decoded_bytes = base64.urlsafe_b64decode(encoded_id + '==')  # Add padding if needed
        decoded_str = decoded_bytes.decode('utf-8')
        # Sometimes it's just a number as string
        if decoded_str.isdigit():
            return decoded_str
        return encoded_id  # Return original if not a simple number
    except:
        return encoded_id  # Return original if decoding fails


def verify_course_exists(classroom_service, course_id):
    """
    Verify that a course exists and is accessible.
    Tries both the original ID and decoded version if it's base64.
    
    Args:
        classroom_service: Authenticated Classroom service object
        course_id: Google Classroom course ID (may be base64-encoded)
        
    Returns:
        tuple: (bool: exists, str: actual_course_id)
    """
    # Try original ID first
    try:
        course = classroom_service.courses().get(id=course_id).execute()
        print(f"  ✓ Course found: {course.get('name', 'Unknown')}")
        return True, course_id
    except:
        pass
    
    # Try decoded ID if it looks like base64
    if not course_id.isdigit():
        decoded_id = decode_base64_id(course_id)
        if decoded_id != course_id:
            try:
                course = classroom_service.courses().get(id=decoded_id).execute()
                print(f"  ✓ Course found: {course.get('name', 'Unknown')} (using decoded ID)")
                return True, decoded_id
            except:
                pass
    
    print(f"  ✗ Error accessing course with ID: {course_id}")
    return False, course_id


def verify_coursework_exists(classroom_service, course_id, coursework_id):
    """
    Verify that a coursework exists and is accessible.
    Tries both the original ID and decoded version if it's base64.
    
    Args:
        classroom_service: Authenticated Classroom service object
        course_id: Google Classroom course ID
        coursework_id: Google Classroom coursework ID (may be base64-encoded)
        
    Returns:
        tuple: (bool: exists, str: actual_coursework_id)
    """
    # Try original ID first
    try:
        coursework = classroom_service.courses().courseWork().get(
            courseId=course_id,
            id=coursework_id
        ).execute()
        print(f"  ✓ Coursework found: {coursework.get('title', 'Unknown')}")
        return True, coursework_id
    except:
        pass
    
    # Try decoded ID if it looks like base64
    if not coursework_id.isdigit():
        decoded_id = decode_base64_id(coursework_id)
        if decoded_id != coursework_id:
            try:
                coursework = classroom_service.courses().courseWork().get(
                    courseId=course_id,
                    id=decoded_id
                ).execute()
                print(f"  ✓ Coursework found: {coursework.get('title', 'Unknown')} (using decoded ID)")
                return True, decoded_id
            except:
                pass
    
    print(f"  ✗ Error accessing coursework with ID: {coursework_id}")
    return False, coursework_id


def list_available_courses(classroom_service):
    """
    List all courses the user has access to.
    Useful for debugging ID issues.
    
    Args:
        classroom_service: Authenticated Classroom service object
        
    Returns:
        list: List of course dictionaries
    """
    try:
        results = classroom_service.courses().list(teacherId='me', courseStates=['ACTIVE']).execute()
        courses = results.get('courses', [])
        return courses
    except Exception as e:
        print(f"Error listing courses: {e}")
        return []


def list_coursework_for_course(classroom_service, course_id):
    """
    List all coursework (assignments) for a given course.
    Useful for finding the correct coursework ID.
    
    Args:
        classroom_service: Authenticated Classroom service object
        course_id: Google Classroom course ID
        
    Returns:
        list: List of coursework dictionaries
    """
    try:
        results = classroom_service.courses().courseWork().list(courseId=course_id).execute()
        coursework_list = results.get('courseWork', [])
        return coursework_list
    except Exception as e:
        print(f"Error listing coursework: {e}")
        return []


def fetch_submissions(classroom_service, course_id, coursework_id):
    """
    Fetch all TURNED_IN submissions for a coursework.
    
    Args:
        classroom_service: Authenticated Classroom service object
        course_id: Google Classroom course ID
        coursework_id: Google Classroom coursework ID
        
    Returns:
        list: List of submission dictionaries
    """
    try:
        submissions = []
        page_token = None
        
        while True:
            results = classroom_service.courses().courseWork().studentSubmissions().list(
                courseId=course_id,
                courseWorkId=coursework_id,
                states=['TURNED_IN'],
                pageToken=page_token
            ).execute()
            
            submissions.extend(results.get('studentSubmissions', []))
            page_token = results.get('nextPageToken')
            
            if not page_token:
                break
        
        return submissions
        
    except Exception as e:
        print(f"Error fetching submissions: {e}")
        print(f"\nTroubleshooting tips:")
        print(f"  1. Verify COURSE_ID and COURSEWORK_ID in your .env file are correct")
        print(f"  2. Make sure you have access to this course as a teacher")
        print(f"  3. Check that the assignment exists and has submissions")
        print(f"  4. Try getting the IDs from the assignment details page (not submissions page)")
        return []


def get_filename(drive_service, file_id):
    """
    Get filename from Google Drive file ID.
    
    Args:
        drive_service: Authenticated Drive service object
        file_id: Google Drive file ID
        
    Returns:
        str: Filename or file_id if not found
    """
    try:
        file_metadata = drive_service.files().get(fileId=file_id, fields='name').execute()
        return file_metadata.get('name', file_id)
    except Exception as e:
        # If we can't get the filename, use the file_id
        return f"file_{file_id[-8:]}"


def load_existing_grades(csv_path):
    """
    Load existing grades from CSV to skip already graded students.
    
    Args:
        csv_path: Path to grades.csv file
        
    Returns:
        set: Set of PDF names that are already graded
    """
    graded_files = set()
    if os.path.exists(csv_path):
        try:
            with open(csv_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    pdf_name = row.get('PDF Name', '').strip()
                    grade = row.get('Total Score', '').strip()
                    # Only consider files with actual grades (not N/A)
                    if pdf_name and grade and grade != 'N/A':
                        graded_files.add(pdf_name)
        except Exception as e:
            print(f"  ⚠️  Warning: Could not read existing grades.csv: {e}")
    return graded_files


def get_attachment_id(submission):
    """
    Extract attachment ID from submission (supports PDF, images, DOCX).
    
    Args:
        submission: Submission dictionary from Classroom API
        
    Returns:
        tuple: (str: Drive file ID, str: mime_type) or (None, None)
    """
    attachments = submission.get('assignmentSubmission', {}).get('attachments', [])
    
    # Supported file types
    supported_mime_types = [
        'application/pdf',
        'image/jpeg', 'image/jpg', 'image/png', 'image/gif', 'image/webp',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # DOCX
        'application/msword'  # DOC
    ]
    
    for attachment in attachments:
        drive_file = attachment.get('driveFile', {})
        if drive_file:
            file_id = drive_file.get('id')
            mime_type = drive_file.get('mimeType', 'application/pdf')
            
            if file_id:
                # Check if it's a supported type
                if any(mime_type.startswith(supported.split('/')[0]) or mime_type == supported 
                       for supported in supported_mime_types):
                    return file_id, mime_type
                # Also accept if mime type is not specified (default to PDF)
                if not mime_type or mime_type == '':
                    return file_id, 'application/pdf'
    
    return None, None


def main():
    """Main grading workflow."""
    
    # Validate environment variables
    if not GEMINI_API_KEYS:
        print("Error: Missing required environment variables.")
        print("Please set at least GEMINI_API_KEY in .env file")
        return
    
    if not COURSE_ID or not COURSEWORK_ID:
        print("Error: Missing required environment variables.")
        print("Please set COURSE_ID and COURSEWORK_ID in .env file")
        return
    
    # Get paths to questions and answer key PDFs from project folder
    project_root = os.path.dirname(os.path.abspath(__file__))
    questions_path = os.path.join(project_root, 'questions.pdf')
    answer_key_path = os.path.join(project_root, 'answer_key.pdf')
    
    # Check for questions PDF
    if not os.path.exists(questions_path):
        print(f"Error: Questions file not found: {questions_path}")
        print("Please place questions.pdf in the project root folder.")
        return
    
    # Check for answer key PDF
    if not os.path.exists(answer_key_path):
        print(f"Error: Answer key file not found: {answer_key_path}")
        print("Please place answer_key.pdf in the project root folder.")
        return
    
    print(f"✓ Using questions: {questions_path}")
    print(f"✓ Using answer key: {answer_key_path}")
    
    # Load and cache questions and answer key PDFs once (they don't change for each student)
    print("📚 Loading questions and answer key PDFs into cache...")
    with open(questions_path, 'rb') as f:
        questions_content = f.read()
    print(f"  ✓ Questions PDF loaded ({len(questions_content)} bytes)")
    
    with open(answer_key_path, 'rb') as f:
        answer_key_content = f.read()
    print(f"  ✓ Answer key PDF loaded ({len(answer_key_content)} bytes)")
    print("  💡 These will be reused for all students (no need to reload)\n")
    
    print("Authenticating with Google APIs...")
    classroom_service, drive_service = get_authenticated_service()
    
    # Try to verify course and coursework (optional - skip if base64 IDs don't work)
    print(f"\n🔍 Verifying course and coursework access...")
    print(f"  Course ID: {COURSE_ID}")
    course_verified, actual_course_id = verify_course_exists(classroom_service, COURSE_ID)
    
    print(f"  Coursework ID: {COURSEWORK_ID}")
    coursework_verified, actual_coursework_id = verify_coursework_exists(classroom_service, actual_course_id, COURSEWORK_ID)
    
    if not course_verified or not coursework_verified:
        print("\n⚠️  Verification failed, but continuing anyway...")
        print("   Will try to fetch submissions with both original and decoded IDs...\n")
    
    # Use the IDs that worked (or original if verification failed)
    final_course_id = actual_course_id if course_verified else COURSE_ID
    final_coursework_id = actual_coursework_id if coursework_verified else COURSEWORK_ID
    
    print(f"\n📥 Fetching submissions for Course {final_course_id}, Coursework {final_coursework_id}...")
    submissions = fetch_submissions(classroom_service, final_course_id, final_coursework_id)
    
    # If that failed and IDs look like base64, try decoded versions
    # If that failed and IDs look like base64, try decoded versions
    if not submissions and (not COURSE_ID.isdigit() or not COURSEWORK_ID.isdigit()):
        print("  Trying with decoded IDs...")
        decoded_course_id = decode_base64_id(COURSE_ID)
        decoded_coursework_id = decode_base64_id(COURSEWORK_ID)
        if decoded_course_id != COURSE_ID or decoded_coursework_id != COURSEWORK_ID:
            submissions = fetch_submissions(classroom_service, decoded_course_id, decoded_coursework_id)
    
    # If still no submissions, try to help user find correct IDs
    if not submissions:
        print("\n❌ Could not fetch submissions. Trying to find correct course IDs...")
        print("\n📋 Listing your available courses:")
        courses = list_available_courses(classroom_service)
        if courses:
            # Find matching course by name or show all
            matching_course = None
            for course in courses:
                course_name = course.get('name', '')
                course_id_api = course.get('id', '')
                print(f"  - {course_name} (ID: {course_id_api})")
                # Check if this might be our course
                if 'Computer Networks' in course_name or course_id_api.isdigit():
                    matching_course = course
            
            # If we found a matching course, list its coursework
            if matching_course:
                print(f"\n📝 Listing coursework for: {matching_course.get('name', 'Unknown')}")
                coursework_list = list_coursework_for_course(classroom_service, matching_course.get('id'))
                if coursework_list:
                    for cw in coursework_list:
                        cw_title = cw.get('title', 'Unknown')
                        cw_id = cw.get('id', 'N/A')
                        cw_state = cw.get('state', 'UNKNOWN_STATE')
                        print(f"  - {cw_title} (ID: {cw_id}, State: {cw_state})")
                        if 'Assignment 2' in cw_title or 'assignment 2' in cw_title.lower():
                            print(f"    ⭐ This might be your Assignment 2!")
                            print(f"    💡 Try updating your .env file:")
                            print(f"       COURSE_ID={matching_course.get('id')}")
                            print(f"       COURSEWORK_ID={cw_id}")
                else:
                    print("  No coursework found for this course.")
            else:
                print("\n💡 Tip: Look for 'Computer Networks Fall 2025' in the list above")
                print("   Use the numeric ID (not base64) in your .env file")
        else:
            print("  No courses found. Make sure you're a teacher in at least one course.")
    
    if not submissions:
        print("No TURNED_IN submissions found.")
        return
    
    print(f"Found {len(submissions)} submissions to grade.")
    print(f"Using {len(GEMINI_API_KEYS)} API key(s) in round-robin rotation")
    
    # Load existing grades to skip already graded students
    existing_grades = load_existing_grades(OUTPUT_CSV)
    if existing_grades:
        print(f"📋 Found {len(existing_grades)} already graded submissions. Will skip them.")
    
    # Create temp directory for files (optional, for debugging)
    temp_dir = tempfile.mkdtemp()
    print(f"Using temporary directory: {temp_dir}")
    
    results = []
    failed_students = []  # Track failed students for retry
    new_results = []  # Track only newly graded students
    
    try:
        # First pass: Grade all students
        for idx, submission in enumerate(submissions, 1):
            # Get attachment (PDF, image, or DOCX)
            file_id, mime_type = get_attachment_id(submission)
            if not file_id:
                file_name = f"submission_{idx}"
                print(f"\n[{idx}/{len(submissions)}] ⚠️  No attachment found")
                result = {
                    'pdf_name': file_name,
                    'student_id': 'N/A',
                    'grade': 'N/A',
                    'q1_score': 'N/A',
                    'q2_score': 'N/A',
                    'q3_score': 'N/A',
                    'feedback': 'No attachment found',
                    'detailed_errors': 'N/A'
                }
                results.append(result)
                continue
            
            # Get filename
            file_name = get_filename(drive_service, file_id)
            
            # Skip if already graded
            if file_name in existing_grades:
                print(f"\n[{idx}/{len(submissions)}] ⏭️  Skipping (already graded): {file_name}")
                continue
            
            # Determine file type for display
            file_type = "PDF"
            if mime_type and mime_type.startswith('image/'):
                file_type = "Image"
            elif mime_type and ('word' in mime_type.lower() or 'document' in mime_type.lower()):
                file_type = "DOCX"
            
            print(f"\n[{idx}/{len(submissions)}] Grading ({file_type}): {file_name}")
            
            # Download file with retry
            print(f"  📥 Downloading {file_type}...")
            file_content, detected_mime = download_file_from_drive(drive_service, file_id)
            if not file_content:
                print(f"  ⚠️  Failed to download {file_type} for {file_name}")
                failed_students.append({
                    'submission': submission,
                    'pdf_name': file_name,
                    'pdf_file_id': file_id,
                    'mime_type': mime_type,
                    'reason': 'download_failed'
                })
                result = {
                    'pdf_name': file_name,
                    'student_id': 'N/A',
                    'grade': 'N/A',
                    'q1_score': 'N/A',
                    'q2_score': 'N/A',
                    'q3_score': 'N/A',
                    'feedback': f'Failed to download {file_type}',
                    'detailed_errors': 'N/A'
                }
                results.append(result)
                new_results.append(result)
                continue
            
            # Use detected mime type if available
            final_mime_type = detected_mime if detected_mime else mime_type
            
            # Grade with Gemini (using cached questions and answer key)
            print(f"  🤖 Grading with Gemini...")
            rate_limit()  # Respect rate limits
            grade_result = grade_with_gemini(file_content, questions_content, answer_key_content, 
                                           pdf_name=file_name, student_mime_type=final_mime_type)
            
            if grade_result:
                total_score = grade_result.get('total_score', 'N/A')
                q1_score = grade_result.get('q1_grade', {}).get('score', 'N/A')
                q2_score = grade_result.get('q2_grade', {}).get('score', 'N/A')
                q3_score = grade_result.get('q3_grade', {}).get('score', 'N/A')
                student_id = grade_result.get('student_id_detected', 'N/A')
                final_feedback = grade_result.get('final_feedback', 'No feedback provided')
                
                # Combine all errors for detailed feedback
                errors = []
                if grade_result.get('q1_grade', {}).get('errors'):
                    errors.append(f"Q1: {grade_result['q1_grade']['errors']}")
                if grade_result.get('q2_grade', {}).get('errors'):
                    errors.append(f"Q2: {grade_result['q2_grade']['errors']}")
                if grade_result.get('q3_grade', {}).get('errors'):
                    errors.append(f"Q3: {grade_result['q3_grade']['errors']}")
                detailed_feedback = ' | '.join(errors) if errors else final_feedback
                
                print(f"  ✅ Grade: {total_score}/30 (Q1: {q1_score}/12, Q2: {q2_score}/3, Q3: {q3_score}/15)")
                print(f"     Student ID: {student_id}")
                result = {
                    'pdf_name': file_name,
                    'student_id': student_id,
                    'grade': total_score,
                    'q1_score': q1_score,
                    'q2_score': q2_score,
                    'q3_score': q3_score,
                    'feedback': final_feedback,
                    'detailed_errors': detailed_feedback
                }
                results.append(result)
                new_results.append(result)
            else:
                print(f"  ⚠️  Grading failed for {file_name}")
                failed_students.append({
                    'submission': submission,
                    'pdf_name': file_name,
                    'pdf_file_id': file_id,
                    'mime_type': final_mime_type,
                    'reason': 'grading_failed'
                })
                result = {
                    'pdf_name': file_name,
                    'student_id': 'N/A',
                    'grade': 'N/A',
                    'q1_score': 'N/A',
                    'q2_score': 'N/A',
                    'q3_score': 'N/A',
                    'feedback': 'Grading API error',
                    'detailed_errors': 'N/A'
                }
                results.append(result)
                new_results.append(result)
        
        # Second pass: Retry failed students
        if failed_students:
            print(f"\n🔄 Retrying {len(failed_students)} failed students...")
            for idx, failed in enumerate(failed_students, 1):
                pdf_name = failed['pdf_name']
                pdf_file_id = failed['pdf_file_id']
                reason = failed['reason']
                
                print(f"\n[Retry {idx}/{len(failed_students)}] {pdf_name} ({reason})")
                
                # Get mime type from failed record
                mime_type = failed.get('mime_type', 'application/pdf')
                
                # Retry download if it was a download failure
                if reason == 'download_failed':
                    print(f"  📥 Retrying file download...")
                    file_content, detected_mime = download_file_from_drive(drive_service, pdf_file_id, max_retries=5)
                    if not file_content:
                        print(f"  ❌ Still failed to download file")
                        continue
                else:
                    # For grading failures, we need to re-download
                    print(f"  📥 Re-downloading file...")
                    file_content, detected_mime = download_file_from_drive(drive_service, pdf_file_id, max_retries=5)
                    if not file_content:
                        print(f"  ❌ Failed to download file")
                        continue
                
                final_mime_type = detected_mime if detected_mime else mime_type
                
                # Retry grading
                print(f"  🤖 Retrying grading with Gemini...")
                rate_limit()  # Respect rate limits
                grade_result = grade_with_gemini(file_content, questions_content, answer_key_content, 
                                               pdf_name=pdf_name, student_mime_type=final_mime_type, max_retries=5)
                
                if grade_result:
                    total_score = grade_result.get('total_score', 'N/A')
                    q1_score = grade_result.get('q1_grade', {}).get('score', 'N/A')
                    q2_score = grade_result.get('q2_grade', {}).get('score', 'N/A')
                    q3_score = grade_result.get('q3_grade', {}).get('score', 'N/A')
                    student_id = grade_result.get('student_id_detected', 'N/A')
                    final_feedback = grade_result.get('final_feedback', 'No feedback provided')
                    
                    # Combine all errors for detailed feedback
                    errors = []
                    if grade_result.get('q1_grade', {}).get('errors'):
                        errors.append(f"Q1: {grade_result['q1_grade']['errors']}")
                    if grade_result.get('q2_grade', {}).get('errors'):
                        errors.append(f"Q2: {grade_result['q2_grade']['errors']}")
                    if grade_result.get('q3_grade', {}).get('errors'):
                        errors.append(f"Q3: {grade_result['q3_grade']['errors']}")
                    detailed_feedback = ' | '.join(errors) if errors else final_feedback
                    
                    print(f"  ✅ Grade: {total_score}/30 (Q1: {q1_score}/12, Q2: {q2_score}/3, Q3: {q3_score}/15)")
                    print(f"     Student ID: {student_id}")
                    
                    # Update the result in results list
                    for result in results:
                        if result['pdf_name'] == pdf_name:
                            result['grade'] = total_score
                            result['student_id'] = student_id
                            result['q1_score'] = q1_score
                            result['q2_score'] = q2_score
                            result['q3_score'] = q3_score
                            result['feedback'] = final_feedback
                            result['detailed_errors'] = detailed_feedback
                            break
                else:
                    print(f"  ❌ Still failed to grade")
    
    finally:
        # Clean up temp directory
        shutil.rmtree(temp_dir, ignore_errors=True)
        print(f"\nCleaned up temporary directory.")
    
    # Load existing results and merge with new results
    existing_results = []
    if os.path.exists(OUTPUT_CSV):
        try:
            with open(OUTPUT_CSV, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    existing_results.append({
                        'pdf_name': row.get('PDF Name', ''),
                        'student_id': row.get('Student ID', ''),
                        'grade': row.get('Total Score', ''),
                        'q1_score': row.get('Q1 Score', ''),
                        'q2_score': row.get('Q2 Score', ''),
                        'q3_score': row.get('Q3 Score', ''),
                        'feedback': row.get('Feedback', ''),
                        'detailed_errors': row.get('Detailed Errors', '')
                    })
        except Exception as e:
            print(f"  ⚠️  Warning: Could not read existing grades.csv: {e}")
    
    # Merge: keep existing, add/update new
    merged_results = {r['pdf_name']: r for r in existing_results}
    for new_result in new_results:
        merged_results[new_result['pdf_name']] = new_result
    
    # Save merged results to CSV
    print(f"\n💾 Saving results to {OUTPUT_CSV}...")
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8') as csvfile:
        fieldnames = ['PDF Name', 'Student ID', 'Total Score', 'Q1 Score', 'Q2 Score', 'Q3 Score', 'Feedback', 'Detailed Errors']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        
        writer.writeheader()
        for result in merged_results.values():
            writer.writerow({
                'PDF Name': result.get('pdf_name', 'N/A'),
                'Student ID': result.get('student_id', 'N/A'),
                'Total Score': result.get('grade', 'N/A'),
                'Q1 Score': result.get('q1_score', 'N/A'),
                'Q2 Score': result.get('q2_score', 'N/A'),
                'Q3 Score': result.get('q3_score', 'N/A'),
                'Feedback': result.get('feedback', 'N/A'),
                'Detailed Errors': result.get('detailed_errors', 'N/A')
            })
    
    newly_graded = len([r for r in new_results if r.get('grade') != 'N/A'])
    total_graded = len([r for r in merged_results.values() if r.get('grade') != 'N/A' and r.get('grade') != ''])
    print(f"✅ Grading complete! Results saved to {OUTPUT_CSV}")
    print(f"Newly graded: {newly_graded} | Total graded: {total_graded}/{len(submissions)}")


if __name__ == '__main__':
    main()

