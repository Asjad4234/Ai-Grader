'use client'

import { useState, useEffect } from 'react'
import GradesTable from '@/components/GradesTable'

interface Student {
  name: string
  studentId?: string
  grade: string | number
  q1Score?: string | number
  q2Score?: string | number
  q3Score?: string | number
  feedback: string
  detailedErrors?: string
}

export default function Home() {
  const [students, setStudents] = useState<Student[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchGrades = async () => {
    try {
      setLoading(true)
      setError(null)
      const response = await fetch('/api/grades')
      
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.error || 'Failed to fetch grades')
      }

      const data = await response.json()
      setStudents(data.students || [])
    } catch (err: any) {
      setError(err.message || 'An error occurred while fetching grades')
      console.error('Error fetching grades:', err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchGrades()
  }, [])

  return (
    <main className="min-h-screen p-8">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-4xl font-bold text-gray-900 mb-2">
            AI Grader - Student Grades
          </h1>
          <p className="text-gray-600">
            View and manage student assignment grades
          </p>
        </div>

        {/* Refresh Button */}
        <div className="mb-6 flex justify-between items-center">
          <button
            onClick={fetchGrades}
            disabled={loading}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
          >
            {loading ? 'Loading...' : '🔄 Refresh Grades'}
          </button>
        </div>

        {/* Loading State */}
        {loading && (
          <div className="text-center py-12">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
            <p className="mt-4 text-gray-600">Loading grades...</p>
          </div>
        )}

        {/* Error State */}
        {error && !loading && (
          <div className="bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg mb-6">
            <p className="font-medium">Error: {error}</p>
            <p className="text-sm mt-1">
              Make sure you have run the Python grading script and that grades.csv exists in the project root.
            </p>
          </div>
        )}

        {/* Grades Table */}
        {!loading && !error && students.length > 0 && (
          <GradesTable students={students} />
        )}

        {/* Empty State */}
        {!loading && !error && students.length === 0 && (
          <div className="text-center py-12 bg-gray-50 rounded-lg">
            <p className="text-gray-600 text-lg">No grades found.</p>
            <p className="text-gray-500 text-sm mt-2">
              Run the Python grading script to generate grades.csv
            </p>
          </div>
        )}
      </div>
    </main>
  )
}

