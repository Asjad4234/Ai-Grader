'use client'

import { useState } from 'react'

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

interface GradesTableProps {
  students: Student[]
}

export default function GradesTable({ students }: GradesTableProps) {
  const [expandedFeedback, setExpandedFeedback] = useState<Set<number>>(new Set())
  const [expandedErrors, setExpandedErrors] = useState<Set<number>>(new Set())
  const [searchTerm, setSearchTerm] = useState('')

  // Filter students based on search term
  const filteredStudents = students.filter((student) =>
    student.name.toLowerCase().includes(searchTerm.toLowerCase())
  )

  // Toggle feedback expansion
  const toggleFeedback = (index: number) => {
    const newExpanded = new Set(expandedFeedback)
    if (newExpanded.has(index)) {
      newExpanded.delete(index)
    } else {
      newExpanded.add(index)
    }
    setExpandedFeedback(newExpanded)
  }

  // Toggle detailed errors expansion
  const toggleErrors = (index: number) => {
    const newExpanded = new Set(expandedErrors)
    if (newExpanded.has(index)) {
      newExpanded.delete(index)
    } else {
      newExpanded.add(index)
    }
    setExpandedErrors(newExpanded)
  }

  // Get grade color based on value
  const getGradeColor = (grade: string | number): string => {
    if (grade === 'N/A' || grade === '') return 'bg-gray-100 text-gray-800'
    
    const numGrade = typeof grade === 'string' ? parseFloat(grade) : grade
    if (isNaN(numGrade)) return 'bg-gray-100 text-gray-800'
    
    if (numGrade >= 27) return 'bg-green-100 text-green-800'
    if (numGrade >= 24) return 'bg-blue-100 text-blue-800'
    if (numGrade >= 21) return 'bg-yellow-100 text-yellow-800'
    if (numGrade >= 18) return 'bg-orange-100 text-orange-800'
    return 'bg-red-100 text-red-800'
  }

  // Truncate feedback text
  const truncateText = (text: string, maxLength: number = 100): string => {
    if (text.length <= maxLength) return text
    return text.substring(0, maxLength) + '...'
  }

  return (
    <div className="w-full">
      {/* Search Bar */}
      <div className="mb-6">
        <input
          type="text"
          placeholder="Search by PDF name..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        />
      </div>

      {/* Results Count */}
      <div className="mb-4 text-sm text-gray-600">
        Showing {filteredStudents.length} of {students.length} submissions
      </div>

      {/* Table */}
      <div className="overflow-x-auto shadow-md rounded-lg">
        <table className="min-w-full bg-white border border-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                PDF Name
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Student ID
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Total Score
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Q1 (12)
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Q2 (3)
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Q3 (15)
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Feedback
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b">
                Detailed Errors
              </th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-200">
            {filteredStudents.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-6 py-4 text-center text-gray-500">
                  No submissions found matching your search.
                </td>
              </tr>
            ) : (
              filteredStudents.map((student, index) => {
                const isFeedbackExpanded = expandedFeedback.has(index)
                const isErrorsExpanded = expandedErrors.has(index)
                const shouldTruncateFeedback = student.feedback.length > 100
                const shouldTruncateErrors = (student.detailedErrors || '').length > 100
                const displayFeedback = isFeedbackExpanded || !shouldTruncateFeedback
                  ? student.feedback
                  : truncateText(student.feedback)
                const displayErrors = isErrorsExpanded || !shouldTruncateErrors
                  ? (student.detailedErrors || 'N/A')
                  : truncateText(student.detailedErrors || 'N/A')

                return (
                  <tr
                    key={index}
                    className="hover:bg-gray-50 transition-colors"
                  >
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      {student.name}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                      {student.studentId || 'N/A'}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${getGradeColor(
                          student.grade
                        )}`}
                      >
                        {student.grade}
                        {typeof student.grade === 'number' || (typeof student.grade === 'string' && !isNaN(parseFloat(student.grade))) ? '/30' : ''}
                      </span>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                      {student.q1Score || 'N/A'}
                      {typeof student.q1Score === 'number' || (typeof student.q1Score === 'string' && !isNaN(parseFloat(student.q1Score as string))) ? '/12' : ''}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                      {student.q2Score || 'N/A'}
                      {typeof student.q2Score === 'number' || (typeof student.q2Score === 'string' && !isNaN(parseFloat(student.q2Score as string))) ? '/3' : ''}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                      {student.q3Score || 'N/A'}
                      {typeof student.q3Score === 'number' || (typeof student.q3Score === 'string' && !isNaN(parseFloat(student.q3Score as string))) ? '/15' : ''}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-700">
                      <div>
                        {displayFeedback}
                        {shouldTruncateFeedback && (
                          <button
                            onClick={() => toggleFeedback(index)}
                            className="ml-2 text-blue-600 hover:text-blue-800 font-medium"
                          >
                            {isFeedbackExpanded ? 'Show less' : 'Show more'}
                          </button>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-600">
                      <div>
                        {displayErrors}
                        {shouldTruncateErrors && student.detailedErrors && (
                          <button
                            onClick={() => toggleErrors(index)}
                            className="ml-2 text-blue-600 hover:text-blue-800 font-medium"
                          >
                            {isErrorsExpanded ? 'Show less' : 'Show more'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

