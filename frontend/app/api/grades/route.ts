import { NextResponse } from 'next/server'
import fs from 'fs'
import path from 'path'
import { parse } from 'csv-parse/sync'

export async function GET() {
  try {
    // Path to grades.csv in project root (two levels up from frontend/app/api/grades)
    const csvPath = path.join(process.cwd(), '..', 'grades.csv')
    
    // Check if file exists
    if (!fs.existsSync(csvPath)) {
      return NextResponse.json(
        { error: 'grades.csv file not found. Please run the Python grading script first.' },
        { status: 404 }
      )
    }

    // Read and parse CSV file
    const fileContent = fs.readFileSync(csvPath, 'utf-8')
    const records = parse(fileContent, {
      columns: true,
      skip_empty_lines: true,
      trim: true,
    })

    // Transform to match frontend expectations
    const students = records.map((record: any) => ({
      name: record['PDF Name'] || record['Student Name'] || record['pdf_name'] || record['student_name'] || '',
      studentId: record['Student ID'] || record['student_id'] || 'N/A',
      grade: record['Total Score'] || record['Grade'] || record['grade'] || 'N/A',
      q1Score: record['Q1 Score'] || record['q1_score'] || 'N/A',
      q2Score: record['Q2 Score'] || record['q2_score'] || 'N/A',
      q3Score: record['Q3 Score'] || record['q3_score'] || 'N/A',
      feedback: record['Feedback'] || record['feedback'] || '',
      detailedErrors: record['Detailed Errors'] || record['detailed_errors'] || '',
    }))

    return NextResponse.json({ students })
  } catch (error: any) {
    console.error('Error reading grades.csv:', error)
    return NextResponse.json(
      { error: 'Failed to read grades file', details: error.message },
      { status: 500 }
    )
  }
}

