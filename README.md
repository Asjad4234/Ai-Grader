# AI Grader - Automated Assignment Grading Tool

Automate the grading of student PDF assignments from Google Classroom using Google's Gemini 1.5 Flash API, with a Next.js frontend to view and manage results.

## Features

- 🔐 Secure OAuth authentication with readonly scopes
- 📥 Automatic download of student submissions from Google Classroom
- 🤖 AI-powered grading using Gemini 1.5 Flash (free tier)
- 📊 Export results to CSV
- ⏱️ Built-in rate limiting for API compliance
- 🎨 Modern Next.js frontend to view and search grades

## Prerequisites

- Python 3.8 or higher
- Node.js 18+ and npm
- Google Cloud Project with Classroom and Drive APIs enabled
- Gemini API key (free tier available)
- Google Classroom course with student submissions

## Setup

### 1. Install Python Dependencies

**Important:** If you encounter timeout errors during installation, try these steps:

1. **First, upgrade pip** (recommended):
   ```bash
   python -m pip install --upgrade pip
   ```

2. **Install with increased timeout**:
   ```bash
   pip install --default-timeout=100 -r requirements.txt
   ```

3. **Or install packages individually** (if timeout persists):
   ```bash
   pip install google-auth-oauthlib
   pip install google-api-python-client
   pip install google-generativeai
   pip install python-dotenv
   ```

4. **Alternative: Use a different index** (if network issues persist):
   ```bash
   pip install -i https://pypi.org/simple -r requirements.txt
   ```

Normal installation (if no timeout issues):
```bash
pip install -r requirements.txt
```

### 2. Google Cloud Console Setup

#### Step 1: Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one

#### Step 2: Enable Required APIs

1. Navigate to **APIs & Services** > **Library**
2. Enable the following APIs:
   - **Google Classroom API**
   - **Google Drive API**

#### Step 3: Create OAuth 2.0 Credentials

1. Go to **APIs & Services** > **Credentials**
2. Click **Create Credentials** > **OAuth client ID**
3. If prompted, configure the OAuth consent screen:
   - Choose **External** (unless you have a Google Workspace)
   - Fill in required fields (App name, User support email, Developer contact)
   - Add scopes:
     - `https://www.googleapis.com/auth/classroom.student-submissions.students.readonly`
     - `https://www.googleapis.com/auth/classroom.courses.readonly`
     - `https://www.googleapis.com/auth/drive.readonly`
   - Add your email as a test user
   - Save and continue
4. For Application type, select **Desktop app**
5. Name it (e.g., "AI Grader")
6. Click **Create**
7. Download the credentials JSON file
8. Rename it to `credentials.json` and place it in the project root

### 3. Get Gemini API Key

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Click **Create API Key**
3. Copy your API key

### 4. Configure Environment Variables

**IMPORTANT:** Create a `.env` file (not `.env.example` or `env.example`) in the **project root directory**.

**Where to place the `.env` file:**
```
AI_Grader/              ← Project root (place .env here)
├── .env                ← CREATE THIS FILE HERE
├── main.py
├── auth.py
├── requirements.txt
├── env.example         ← This is just a template, don't put real keys here
└── frontend/
```

**Steps to create `.env`:**

1. **In the project root** (`C:\Users\hp\Documents\AI_Grader\`), create a new file named `.env`
   - You can do this by:
     - Copying `env.example` to `.env`: 
       ```powershell
       copy env.example .env
       ```
     - Or creating a new file named `.env` manually

2. **Edit the `.env` file** and add your actual values:
   ```env
   GEMINI_API_KEY=your_first_api_key_here
   GEMINI_API_KEY_2=your_second_api_key_here
   GEMINI_API_KEY_3=your_third_api_key_here
   GEMINI_API_KEY_4=your_fourth_api_key_here
   COURSE_ID=123456789012
   COURSEWORK_ID=987654321098
   ```
   - **GEMINI_API_KEY** (required): Your primary Gemini API key
   - **GEMINI_API_KEY_2** (optional): Second API key for round-robin rotation
   - **GEMINI_API_KEY_3** (optional): Third API key for round-robin rotation
   - **GEMINI_API_KEY_4** (optional): Fourth API key for round-robin rotation
   - Replace `123456789012` with your actual Course ID (from Step 5)
   - Replace `987654321098` with your actual Coursework ID (from Step 5)
   
   **Multiple API Keys:** If you provide multiple API keys, the script will automatically rotate between them (round-robin) to distribute the load and avoid rate limits. With 4 keys and 30-second delay, each key gets ~0.5 requests/minute (well under the 30 RPM limit).

**Security Note:** 
- ⚠️ **Never commit `.env` to git** - it contains your API keys
- ✅ The `.gitignore` file already excludes `.env` from version control
- ✅ Keep `env.example` as a template (without real keys) for others to copy
- ⚠️ **If you put your API key in `env.example`, move it to `.env` instead** - `env.example` is just a template

### 5. Get Course and Coursework IDs

#### Finding Course ID:

1. Go to [Google Classroom](https://classroom.google.com/)
2. Click on the course you want to grade assignments for
3. Look at the URL in your browser's address bar
4. The URL will look like: `https://classroom.google.com/c/123456789012` or `https://classroom.google.com/c/NzgwMTEwMDI1NjM0`
5. The string after `/c/` is your **COURSE_ID**
   - It can be a number: `123456789012`
   - Or a base64-encoded string: `NzgwMTEwMDI1NjM0`
   - **Copy it exactly as it appears in the URL**

#### Finding Coursework ID:

1. While in your Google Classroom course, click on the **specific assignment** you want to grade
2. Look at the URL in your browser's address bar
3. The URL will look like: 
   - `https://classroom.google.com/c/123456789012/a/987654321098/details`
   - Or: `https://classroom.google.com/c/NzgwMTEwMDI1NjM0/a/ODE4MzczNzU4MjMx/submissions/...`
4. The string after `/a/` is your **COURSEWORK_ID**
   - **Copy it exactly as it appears in the URL** (don't modify it)

**Visual Guide:**
```
URL: https://classroom.google.com/c/[COURSE_ID]/a/[COURSEWORK_ID]/submissions/...
                              ↑              ↑
                         Copy this      Copy this (exactly as shown)
```

**Example from your URL:**
From: `https://classroom.google.com/c/NzgwMTEwMDI1NjM0/a/ODE4MzczNzU4MjMx/submissions/...`
- **COURSE_ID** = `NzgwMTEwMDI1NjM0`
- **COURSEWORK_ID** = `ODE4MzczNzU4MjMx`

**Important Notes:**
- IDs can be numbers or base64-encoded strings - both work with the API
- **Copy the IDs exactly as they appear** - don't decode or modify them
- Make sure you're looking at the assignment submissions page to get the COURSEWORK_ID
- The COURSEWORK_ID is specific to each assignment - if you have multiple assignments, each will have a different COURSEWORK_ID

### 6. Install Frontend Dependencies

```bash
cd frontend
npm install
```

## Usage

### Running the Grading Script

1. Prepare your answer key PDF file

2. Run the Python script:
   ```bash
   python main.py
   ```

3. On first run, you'll be prompted to authenticate:
   - A browser window will open
   - Sign in with your Google account
   - Grant the requested permissions
   - A `token.json` file will be created for future runs

4. When prompted, enter the path to your answer key PDF

5. Wait for grading to complete:
   - With 1 API key: ~30 seconds per student (2 requests/minute)
   - With 4 API keys: ~7.5 seconds per student (8 requests/minute total, ~2 per key)
   - The script automatically retries failed downloads and grading attempts
   - Failed students are retried at the end

6. Results will be saved to `grades.csv` in the project root

### Running the Frontend

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```

2. Start the development server:
   ```bash
   npm run dev
   ```

3. Open your browser and navigate to `http://localhost:3000`

4. The frontend will automatically load grades from `grades.csv`

5. Use the search bar to filter students by name

6. Click "Show more" on any feedback to see the full text

7. Click "🔄 Refresh Grades" to reload the CSV file

## Frontend Features

- **Table View**: Clean, responsive table displaying all student grades
- **Search**: Real-time search by student name
- **Color Coding**: Grades are color-coded by performance:
  - Green: 27-30 (Excellent)
  - Blue: 24-26 (Good)
  - Yellow: 21-23 (Average)
  - Orange: 18-20 (Below Average)
  - Red: Below 18 (Needs Improvement)
- **Expandable Feedback**: Long feedback text can be expanded/collapsed
- **Auto-refresh**: Manual refresh button to reload latest grades

## API Endpoint

The frontend includes a Next.js API route at `/api/grades` that:
- Reads `grades.csv` from the project root
- Parses the CSV data
- Returns JSON format: `{students: [{name, grade, feedback}]}`

## Output

The Python script generates `grades.csv` with the following columns:
- **Student Name**: Full name of the student
- **Grade**: Numerical grade out of 30
- **Feedback**: AI-generated feedback

## Rate Limiting & Retry Logic

- **Rate Limit**: 30 seconds between requests (2 requests/minute per key)
- **Multiple API Keys**: Supports up to 4 API keys with automatic round-robin rotation
  - Add `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`, and `GEMINI_API_KEY_4` to your `.env` file
  - Keys are rotated automatically on each request (round-robin)
  - With 4 keys: ~7.5 seconds per student (8 requests/minute total, ~2 per key)
  - Each key gets 1 request per 2 minutes (safe for 30 RPM limit)
- **Retry Logic**: Automatically retries failed operations:
  - PDF downloads (network errors, timeouts, incomplete reads)
  - Grading requests (429, 504, 503 errors)
  - Exponential backoff: 5s, 10s, 20s delays
- **Failed Student Retry**: After the first pass, automatically retries all failed students
- You can adjust `RATE_LIMIT_DELAY`, `MAX_RETRIES`, and `RETRY_DELAY` in `main.py` if needed

## Project Structure

```
AI_Grader/
├── frontend/                 # Next.js application
│   ├── app/
│   │   ├── api/
│   │   │   └── grades/
│   │   │       └── route.ts  # API endpoint to read CSV
│   │   ├── page.tsx           # Main grades display page
│   │   └── layout.tsx         # Root layout
│   ├── components/
│   │   └── GradesTable.tsx    # Reusable table component
│   ├── package.json
│   └── ...
├── main.py                    # Python grading script
├── auth.py                    # OAuth authentication
├── requirements.txt           # Python dependencies
└── README.md                  # This file
```

## Security Notes

- This tool uses **readonly** scopes only - it cannot delete or modify any Classroom or Drive data
- Your `credentials.json` and `token.json` files contain sensitive information - do not commit them to version control
- The `.gitignore` file is configured to exclude these files

## Troubleshooting

### "pip install timeout error" or "Read timed out"
- **Upgrade pip first**: `python -m pip install --upgrade pip`
- **Increase timeout**: `pip install --default-timeout=100 -r requirements.txt`
- **Install packages individually** to identify which one is causing issues
- **Check your internet connection** - the `google-api-python-client` package is large (~12MB)
- **Try using a different network** or retry during off-peak hours
- **Use pip cache**: `pip install --cache-dir .pip-cache -r requirements.txt`

### "credentials.json not found"
- Make sure you've downloaded the OAuth credentials from Google Cloud Console
- Rename the file to exactly `credentials.json` in the project root

### "No TURNED_IN submissions found"
- Verify your `COURSE_ID` and `COURSEWORK_ID` are correct
- Ensure students have actually turned in their assignments
- Check that you have permission to view the course

### "Error downloading PDF"
- Verify the student's submission has a PDF attachment
- Check that you have Drive API access

### "Grading API error"
- Verify your Gemini API key is correct
- Check your internet connection
- Ensure the answer key PDF path is correct and accessible

### Frontend: "grades.csv file not found"
- Make sure you've run the Python grading script first
- Verify `grades.csv` exists in the project root (not in the frontend directory)
- Check that the file path is correct

### Frontend: "Failed to read grades file"
- Ensure the CSV file is properly formatted
- Check file permissions
- Verify the CSV has the correct column headers: "Student Name", "Grade", "Feedback"

## License

This project is provided as-is for educational purposes.

