
'use client'

import { useState, useRef, useCallback } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Upload, FileSpreadsheet, AlertCircle, CheckCircle, X, FileText, Download } from 'lucide-react'
import { useToast } from '@/hooks/use-toast'
import * as XLSX from 'xlsx'
import Papa from 'papaparse'

interface UploadResult {
  success: boolean
  totalProcessed: number
  successCount: number
  errorCount: number
  duplicateCount: number
  warningCount: number
  errors: string[]
  warnings: string[]
  summary: string
  categoryStats: {
    withCategory: number
    withoutCategory: number
    validCategories: number
    invalidCategories: number
    invalidCategoryValues: string[]
  }
  descriptionStats: {
    withDescription: number
    withoutDescription: number
    truncatedDescriptions: number
  }
}

interface SpreadsheetUploadProps {
  onUploadComplete: () => void // Callback to refresh the dashboard data
}

export function SpreadsheetUpload({ onUploadComplete }: SpreadsheetUploadProps) {
  const [isDragOver, setIsDragOver] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [isUploading, setIsUploading] = useState(false)
  const [uploadResult, setUploadResult] = useState<UploadResult | null>(null)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const { toast } = useToast()

  const acceptedFileTypes = [
    '.xlsx', '.xls', '.csv'
  ]

  const acceptedMimeTypes = [
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', // .xlsx
    'application/vnd.ms-excel', // .xls
    'text/csv', // .csv
    'application/csv'
  ]

  const validateFile = (file: File): boolean => {
    const fileExtension = file.name.toLowerCase().split('.').pop()
    const isValidExtension = acceptedFileTypes.some(type => type.slice(1) === fileExtension)
    const isValidMimeType = acceptedMimeTypes.includes(file.type) || file.type === ''

    if (!isValidExtension && !isValidMimeType) {
      toast({
        title: 'Invalid File Type',
        description: 'Please upload an Excel (.xlsx, .xls) or CSV (.csv) file.',
        variant: 'destructive'
      })
      return false
    }

    if (file.size > 10 * 1024 * 1024) { // 10MB limit
      toast({
        title: 'File Too Large',
        description: 'Please upload a file smaller than 10MB.',
        variant: 'destructive'
      })
      return false
    }

    return true
  }

  const parseExcelFile = (file: File): Promise<any[]> => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = (e) => {
        try {
          const data = new Uint8Array(e.target?.result as ArrayBuffer)
          const workbook = XLSX.read(data, { type: 'array' })
          const firstSheetName = workbook.SheetNames[0]
          const worksheet = workbook.Sheets[firstSheetName]
          const jsonData = XLSX.utils.sheet_to_json(worksheet)
          resolve(jsonData)
        } catch (error) {
          reject(error)
        }
      }
      reader.onerror = reject
      reader.readAsArrayBuffer(file)
    })
  }

  const parseCsvFile = (file: File): Promise<any[]> => {
    return new Promise((resolve, reject) => {
      Papa.parse(file, {
        header: true,
        skipEmptyLines: true,
        complete: (results) => {
          if (results.errors?.length > 0) {
            reject(new Error(`CSV parsing errors: ${results.errors.map(e => e.message).join(', ')}`))
          } else {
            resolve(results.data)
          }
        },
        error: reject
      })
    })
  }

  const processFileData = async (file: File): Promise<any[]> => {
    const fileExtension = file.name.toLowerCase().split('.').pop()
    
    if (fileExtension === 'csv') {
      return await parseCsvFile(file)
    } else {
      return await parseExcelFile(file)
    }
  }

  const handleFileUpload = async (file: File) => {
    if (!validateFile(file)) return

    setIsUploading(true)
    setUploadProgress(0)
    setUploadResult(null)
    setSelectedFile(file)

    try {
      // Step 1: Parse file
      setUploadProgress(20)
      const rawData = await processFileData(file)

      if (!rawData || rawData.length === 0) {
        throw new Error('No data found in the file')
      }

      // Step 2: Process and upload data
      setUploadProgress(40)
      
      const formData = new FormData()
      formData.append('file', file)
      formData.append('data', JSON.stringify(rawData))

      console.log('📤 Sending upload request...')
      const response = await fetch('/api/admin/upload-spreadsheet', {
        method: 'POST',
        body: formData
      })

      console.log('📥 Received response:', {
        ok: response.ok,
        status: response.status,
        statusText: response.statusText,
        headers: Object.fromEntries(response.headers.entries())
      })

      if (!response.ok) {
        console.log('❌ Response not OK, parsing error...')
        try {
          const errorData = await response.json()
          console.log('❌ Error data:', errorData)
          throw new Error(errorData.error || 'Upload failed')
        } catch (jsonError) {
          console.error('❌ Failed to parse error response as JSON:', jsonError)
          throw new Error(`Upload failed with status ${response.status}: ${response.statusText}`)
        }
      }

      setUploadProgress(80)
      console.log('📊 Parsing success response...')
      
      let result: UploadResult
      try {
        // Clone the response so we can read it multiple times if needed
        const responseClone = response.clone()
        result = await response.json()
        console.log('✅ Successfully parsed response:', result)
      } catch (jsonError) {
        console.error('❌ Failed to parse success response as JSON:', jsonError)
        // Try to get response text using the cloned response
        try {
          const responseClone = response.clone()
          const responseText = await responseClone.text()
          console.log('❌ Response text:', responseText)
        } catch (textError) {
          console.error('❌ Could not even read response as text:', textError)
        }
        throw new Error('Server returned invalid response format')
      }
      
      setUploadProgress(100)
      setUploadResult(result)

      if (result.success) {
        toast({
          title: 'Upload Successful',
          description: result.summary,
        })
        onUploadComplete() // Refresh the dashboard data
      } else {
        toast({
          title: 'Upload Completed with Issues',
          description: result.summary,
          variant: 'destructive'
        })
      }

    } catch (error) {
      console.error('Upload error:', error)
      toast({
        title: 'Upload Failed',
        description: error instanceof Error ? error.message : 'An unexpected error occurred',
        variant: 'destructive'
      })
      setUploadResult({
        success: false,
        totalProcessed: 0,
        successCount: 0,
        errorCount: 1,
        duplicateCount: 0,
        warningCount: 0,
        errors: [error instanceof Error ? error.message : 'Unknown error'],
        warnings: [],
        summary: 'Upload failed',
        categoryStats: {
          withCategory: 0,
          withoutCategory: 0,
          validCategories: 0,
          invalidCategories: 0,
          invalidCategoryValues: []
        },
        descriptionStats: {
          withDescription: 0,
          withoutDescription: 0,
          truncatedDescriptions: 0
        }
      })
    } finally {
      setIsUploading(false)
      setUploadProgress(0)
    }
  }

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setIsDragOver(true)
  }, [])

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setIsDragOver(false)
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setIsDragOver(false)
    
    const files = Array.from(e.dataTransfer.files)
    if (files.length > 0) {
      handleFileUpload(files[0])
    }
  }, [])

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (files && files.length > 0) {
      handleFileUpload(files[0])
    }
  }

  const resetUpload = () => {
    setSelectedFile(null)
    setUploadResult(null)
    setUploadProgress(0)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  return (
    <Card className="mb-6">
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Upload className="h-5 w-5" />
              Bulk Upload Spreadsheet
            </CardTitle>
            <CardDescription>
              Upload Excel or CSV files to add multiple businesses at once
            </CardDescription>
          </div>
          {(selectedFile || uploadResult) && (
            <Button 
              variant="outline" 
              size="sm" 
              onClick={resetUpload}
              disabled={isUploading}
            >
              <X className="h-4 w-4 mr-2" />
              Clear
            </Button>
          )}
        </div>
      </CardHeader>
      
      <CardContent className="space-y-4">
        {/* File Format Information */}
        <Alert>
          <FileText className="h-4 w-4" />
          <AlertDescription>
            <div className="space-y-2">
              <p><strong>Expected columns:</strong> Name, Country, Lightning (Yes/No), Website (optional), Category (optional), Description (optional)</p>
              <p><strong>Category columns:</strong> Supports "Category", "Categories", "Business Category", "Type", "Business Type", or "Industry"</p>
              <p><strong>Supported formats:</strong> Excel (.xlsx, .xls) and CSV (.csv) files</p>
              <p><strong>File size limit:</strong> 10MB maximum</p>
              <p><strong>Character limits:</strong> Business names 60 chars max, descriptions 300 chars max (longer content will be automatically truncated)</p>
              <p><strong>Categories:</strong> E-commerce, Tech, Health, Travel, Media, Education, Sustainability, Services, Food & Beverages, Apparel, Adult, Art & Collectibles, Legal & Services, Charity, Other</p>
              <div className="flex items-center gap-2 mt-2">
                <Badge variant="outline">
                  <Download className="h-3 w-3 mr-1" />
                  Sample Template
                </Badge>
              </div>
            </div>
          </AlertDescription>
        </Alert>

        {/* Upload Area */}
        {!selectedFile && !uploadResult && (
          <div
            className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors cursor-pointer ${
              isDragOver 
                ? 'border-[#0078FF] bg-blue-50' 
                : 'border-gray-300 hover:border-gray-400'
            }`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <FileSpreadsheet className={`h-12 w-12 mx-auto mb-4 ${
              isDragOver ? 'text-[#0078FF]' : 'text-gray-400'
            }`} />
            <p className="text-lg font-medium mb-2">
              {isDragOver ? 'Drop your file here' : 'Drag & drop your spreadsheet here'}
            </p>
            <p className="text-gray-500 mb-4">or click to browse files</p>
            <Button variant="outline" disabled={isUploading}>
              <Upload className="h-4 w-4 mr-2" />
              Choose File
            </Button>
            <input
              ref={fileInputRef}
              type="file"
              accept={acceptedFileTypes.join(',')}
              onChange={handleFileSelect}
              className="hidden"
            />
          </div>
        )}

        {/* Upload Progress */}
        {isUploading && selectedFile && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium">Uploading {selectedFile.name}</span>
              <span className="text-sm text-gray-500">{uploadProgress}%</span>
            </div>
            <Progress value={uploadProgress} className="w-full" />
            <p className="text-sm text-gray-600">
              {uploadProgress < 20 && 'Preparing file...'}
              {uploadProgress >= 20 && uploadProgress < 40 && 'Parsing spreadsheet...'}
              {uploadProgress >= 40 && uploadProgress < 80 && 'Uploading and processing data...'}
              {uploadProgress >= 80 && uploadProgress < 100 && 'Finalizing...'}
              {uploadProgress === 100 && 'Complete!'}
            </p>
          </div>
        )}

        {/* Upload Results */}
        {uploadResult && !isUploading && (
          <div className="space-y-4">
            <Alert className={uploadResult.success ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'}>
              {uploadResult.success ? (
                <CheckCircle className="h-4 w-4 text-green-600" />
              ) : (
                <AlertCircle className="h-4 w-4 text-red-600" />
              )}
              <AlertDescription>
                <div className="space-y-2">
                  <p className="font-medium">{uploadResult.summary}</p>
                  
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-2 mt-3">
                    <div className="bg-white/50 p-2 rounded">
                      <div className="text-lg font-bold">{uploadResult.totalProcessed}</div>
                      <div className="text-xs text-gray-600">Total Processed</div>
                    </div>
                    <div className="bg-white/50 p-2 rounded">
                      <div className="text-lg font-bold text-green-600">{uploadResult.successCount}</div>
                      <div className="text-xs text-gray-600">Successfully Added</div>
                    </div>
                    <div className="bg-white/50 p-2 rounded">
                      <div className="text-lg font-bold text-[#0078FF]">{uploadResult.duplicateCount}</div>
                      <div className="text-xs text-gray-600">Duplicates Skipped</div>
                    </div>
                    <div className="bg-white/50 p-2 rounded">
                      <div className="text-lg font-bold text-yellow-600">{uploadResult.warningCount || 0}</div>
                      <div className="text-xs text-gray-600">Warnings</div>
                    </div>
                    <div className="bg-white/50 p-2 rounded">
                      <div className="text-lg font-bold text-red-600">{uploadResult.errorCount}</div>
                      <div className="text-xs text-gray-600">Errors</div>
                    </div>
                  </div>

                  {/* Category and Description Statistics */}
                  {(uploadResult.categoryStats || uploadResult.descriptionStats) && (
                    <div className="mt-4 p-3 bg-white/30 rounded-lg">
                      <p className="font-medium text-gray-700 mb-3">Import Details:</p>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        
                        {/* Category Statistics */}
                        {uploadResult.categoryStats && (
                          <div className="space-y-2">
                            <p className="text-sm font-medium text-gray-600">Categories:</p>
                            <div className="space-y-1 text-sm">
                              <div className="flex justify-between">
                                <span>With categories:</span>
                                <span className="font-medium text-green-600">{uploadResult.categoryStats.withCategory}</span>
                              </div>
                              <div className="flex justify-between">
                                <span>Without categories:</span>
                                <span className="font-medium text-gray-500">{uploadResult.categoryStats.withoutCategory}</span>
                              </div>
                              {uploadResult.categoryStats.validCategories > 0 && (
                                <div className="flex justify-between">
                                  <span>Valid categories:</span>
                                  <span className="font-medium text-green-600">{uploadResult.categoryStats.validCategories}</span>
                                </div>
                              )}
                              {uploadResult.categoryStats.invalidCategories > 0 && (
                                <div className="flex justify-between">
                                  <span>Unrecognized categories:</span>
                                  <span className="font-medium text-yellow-600">{uploadResult.categoryStats.invalidCategories}</span>
                                </div>
                              )}
                            </div>
                          </div>
                        )}

                        {/* Description Statistics */}
                        {uploadResult.descriptionStats && (
                          <div className="space-y-2">
                            <p className="text-sm font-medium text-gray-600">Descriptions:</p>
                            <div className="space-y-1 text-sm">
                              <div className="flex justify-between">
                                <span>With descriptions:</span>
                                <span className="font-medium text-green-600">{uploadResult.descriptionStats.withDescription}</span>
                              </div>
                              <div className="flex justify-between">
                                <span>Without descriptions:</span>
                                <span className="font-medium text-gray-500">{uploadResult.descriptionStats.withoutDescription}</span>
                              </div>
                              {uploadResult.descriptionStats.truncatedDescriptions > 0 && (
                                <div className="flex justify-between">
                                  <span>Truncated descriptions:</span>
                                  <span className="font-medium text-yellow-600">{uploadResult.descriptionStats.truncatedDescriptions}</span>
                                </div>
                              )}
                            </div>
                          </div>
                        )}
                      </div>

                      {/* Show invalid category values if any */}
                      {uploadResult.categoryStats?.invalidCategoryValues?.length > 0 && (
                        <div className="mt-3 p-2 bg-yellow-50 rounded">
                          <p className="text-sm font-medium text-yellow-700 mb-1">Unrecognized categories found:</p>
                          <div className="flex flex-wrap gap-1">
                            {uploadResult.categoryStats.invalidCategoryValues.map((category, index) => (
                              <Badge key={index} variant="outline" className="text-xs">
                                {category}
                              </Badge>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {uploadResult.warnings?.length > 0 && (
                    <div className="mt-3">
                      <p className="font-medium text-yellow-700 mb-2">Warnings:</p>
                      <ul className="text-sm text-yellow-600 space-y-1 max-h-32 overflow-y-auto">
                        {uploadResult.warnings.map((warning, index) => (
                          <li key={index} className="flex items-start gap-2">
                            <span className="text-yellow-400 mt-0.5">•</span>
                            <span>{warning}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {uploadResult.errors?.length > 0 && (
                    <div className="mt-3">
                      <p className="font-medium text-red-700 mb-2">Errors encountered:</p>
                      <ul className="text-sm text-red-600 space-y-1 max-h-32 overflow-y-auto">
                        {uploadResult.errors.map((error, index) => (
                          <li key={index} className="flex items-start gap-2">
                            <span className="text-red-400 mt-0.5">•</span>
                            <span>{error}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </AlertDescription>
            </Alert>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
