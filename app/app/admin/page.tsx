
'use client'

import { useSession, signIn, signOut } from 'next-auth/react'
import { useEffect, useState } from 'react'
import { Header } from '@/components/header'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Loader2, CheckCircle, XCircle, Clock, Database, Settings, FileText, Upload, Download, Trash2, Edit, Eye, Search, LogOut } from 'lucide-react'
import { BUSINESS_CATEGORIES } from '@/lib/constants'
import { fmtDate } from '@/lib/format-date'

interface Submission {
  id: string
  name: string
  lightningAccepted: boolean
  website?: string
  description?: string
  status: string
  createdAt: string
  country: {
    name: string
  }
  category?: string
}

interface ChangeRequest {
  id: string
  businessId: string
  reason: string
  status: string
  createdAt: string
  requestType: string
  // Original data
  originalName: string
  originalCountryId: string
  originalLightningAccepted: boolean
  originalWebsite: string | null
  originalDescription: string | null
  originalCategory: string | null
  // Proposed data
  proposedName: string | null
  proposedCountryId: string | null
  proposedLightningAccepted: boolean | null
  proposedWebsite: string | null
  proposedDescription: string | null
  proposedCategory: string | null
  business: {
    name: string
  }
  originalCountry: {
    name: string
  }
  proposedCountry?: {
    name: string
  }
}

interface Business {
  id: string
  name: string
  category?: string
  countryId: string
  website?: string
  description?: string
  country: {
    id: string
    name: string
    code: string
    flagUrl: string
  }
  lightningAccepted: boolean
  createdAt: string
  status: string
}

export default function AdminPage() {
  const { data: session, status } = useSession()
  const [submissions, setSubmissions] = useState<Submission[]>([])
  const [changeRequests, setChangeRequests] = useState<ChangeRequest[]>([])
  const [businesses, setBusinesses] = useState<Business[]>([])
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState<string | null>(null)
  const [uploadLoading, setUploadLoading] = useState(false)
  const [deleteAllLoading, setDeleteAllLoading] = useState(false)
  const [activeTab, setActiveTab] = useState('pending-listings')
  const [newEmail, setNewEmail] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [adminUsers, setAdminUsers] = useState<any[]>([])
  const [loadingAdminUsers, setLoadingAdminUsers] = useState(false)
  const [moderators, setModerators] = useState<any[]>([])
  const [loadingModerators, setLoadingModerators] = useState(false)
  const [newModeratorEmail, setNewModeratorEmail] = useState('')
  const [addingModerator, setAddingModerator] = useState(false)
  
  // Business editing state
  const [editingBusiness, setEditingBusiness] = useState<Business | null>(null)
  const [countries, setCountries] = useState<any[]>([])
  const [loadingCountries, setLoadingCountries] = useState(false)
  
  // Filter state for current listings
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCountry, setSelectedCountry] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('')

  useEffect(() => {
    if (status === 'authenticated' && (session?.user?.role === 'admin' || session?.user?.role === 'moderator')) {
      loadData()
    }
  }, [session, status])

  const loadAdminUsers = async () => {
    try {
      setLoadingAdminUsers(true)
      const response = await fetch('/api/admin/users')
      if (response.ok) {
        const data = await response.json()
        setAdminUsers(data.adminUsers || [])
      } else {
        console.error('Failed to load admin users')
      }
    } catch (error) {
      console.error('Error loading admin users:', error)
    } finally {
      setLoadingAdminUsers(false)
    }
  }

  const loadModerators = async () => {
    try {
      setLoadingModerators(true)
      const response = await fetch('/api/admin/moderators')
      if (response.ok) {
        const data = await response.json()
        setModerators(data.moderators || [])
      } else {
        console.error('Failed to load moderators')
      }
    } catch (error) {
      console.error('Error loading moderators:', error)
    } finally {
      setLoadingModerators(false)
    }
  }

  const handleAddModerator = async () => {
    if (!newModeratorEmail) {
      alert('Please enter an email address')
      return
    }

    setAddingModerator(true)
    try {
      const response = await fetch('/api/admin/moderators', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: newModeratorEmail })
      })

      if (response.ok) {
        const result = await response.json()
        alert(result.message)
        setNewModeratorEmail('')
        loadModerators() // Refresh the list
      } else {
        const error = await response.json()
        alert('Failed to add moderator: ' + (error.error || 'Unknown error'))
      }
    } catch (error) {
      console.error('Error adding moderator:', error)
      alert('Error adding moderator')
    } finally {
      setAddingModerator(false)
    }
  }

  const handleRemoveModerator = async (moderatorId: string, email: string) => {
    if (!confirm(`Are you sure you want to remove ${email} as a moderator? They will be demoted to a regular user.`)) {
      return
    }

    try {
      const response = await fetch(`/api/admin/moderators/${moderatorId}`, {
        method: 'DELETE'
      })

      if (response.ok) {
        const result = await response.json()
        alert(result.message)
        loadModerators() // Refresh the list
      } else {
        const error = await response.json()
        alert('Failed to remove moderator: ' + (error.error || 'Unknown error'))
      }
    } catch (error) {
      console.error('Error removing moderator:', error)
      alert('Error removing moderator')
    }
  }

  const loadData = async () => {
    try {
      setLoading(true)
      console.log('Loading data for user role:', session?.user?.role)
      
      // Load submissions
      const submissionsRes = await fetch('/api/submissions')
      if (submissionsRes.ok) {
        const submissionsData = await submissionsRes.json()
        console.log('Loaded submissions:', submissionsData?.length || 0)
        setSubmissions(submissionsData || [])
      } else {
        console.error('Failed to load submissions:', submissionsRes.status, await submissionsRes.text())
      }

      // Load change requests
      const changeRequestsRes = await fetch('/api/change-requests')
      if (changeRequestsRes.ok) {
        const changeRequestsData = await changeRequestsRes.json()
        console.log('Loaded change requests:', changeRequestsData?.length || 0)
        setChangeRequests(changeRequestsData || [])
      } else {
        console.error('Failed to load change requests:', changeRequestsRes.status, await changeRequestsRes.text())
      }

      // Load businesses (admin API - gets all businesses)
      const businessesRes = await fetch('/api/admin/businesses')
      if (businessesRes.ok) {
        const businessesData = await businessesRes.json()
        console.log('Loaded businesses:', businessesData?.businesses?.length || 0)
        setBusinesses(businessesData?.businesses || [])
      } else {
        console.error('Failed to load businesses:', businessesRes.status, await businessesRes.text())
      }
    } catch (error) {
      console.error('Error loading data:', error)
    } finally {
      setLoading(false)
    }
  }

  const loadCountries = async () => {
    if (countries.length === 0) {
      setLoadingCountries(true)
      try {
        console.log('Loading countries...')
        const response = await fetch('/api/countries/all')
        if (response.ok) {
          const data = await response.json()
          console.log('Countries loaded:', data.length)
          setCountries(data || [])
        } else {
          console.error('Failed to load countries:', response.status, response.statusText)
          throw new Error(`Failed to load countries: ${response.status}`)
        }
      } catch (error) {
        console.error('Error fetching countries:', error)
        throw error
      } finally {
        setLoadingCountries(false)
      }
    }
  }

  const handleEditBusiness = async (business: Business) => {
    try {
      console.log('Opening edit dialog for business:', business)
      setEditingBusiness(business)
      await loadCountries()
    } catch (error) {
      console.error('Error opening edit dialog:', error)
      alert('Error opening edit dialog. Please try again.')
    }
  }

  // Filter businesses based on search query, country, and category
  const getFilteredBusinesses = () => {
    return businesses
      .filter(b => b.status === 'approved')
      .filter(business => {
        // Search filter
        const matchesSearch = !searchQuery || 
          business.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
          business.description?.toLowerCase().includes(searchQuery.toLowerCase()) ||
          business.website?.toLowerCase().includes(searchQuery.toLowerCase())
        
        // Country filter
        const matchesCountry = !selectedCountry || selectedCountry === 'all' || 
          business.country?.name === selectedCountry ||
          business.countryId === selectedCountry
        
        // Category filter
        const matchesCategory = !selectedCategory || selectedCategory === 'all' || 
          business.category === selectedCategory ||
          (selectedCategory === 'none' && !business.category)
        
        return matchesSearch && matchesCountry && matchesCategory
      })
  }

  // Get unique countries from businesses for filter dropdown
  const getUniqueCountries = () => {
    const uniqueCountries = new Map()
    businesses
      .filter(b => b.status === 'approved' && b.country)
      .forEach(business => {
        if (business.country && !uniqueCountries.has(business.country.name)) {
          uniqueCountries.set(business.country.name, business.country)
        }
      })
    return Array.from(uniqueCountries.values()).sort((a, b) => a.name.localeCompare(b.name))
  }

  // Get unique categories from businesses for filter dropdown
  const getUniqueCategories = (): string[] => {
    const categories = new Set<string>()
    businesses
      .filter(b => b.status === 'approved')
      .forEach(business => {
        if (business.category) {
          categories.add(business.category)
        } else {
          categories.add('none')
        }
      })
    return Array.from(categories).sort()
  }

  const handleUpdateBusiness = async (updatedData: any) => {
    if (!editingBusiness) return

    setActionLoading(editingBusiness.id)
    try {
      const response = await fetch(`/api/admin/businesses/${editingBusiness.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updatedData)
      })

      if (response.ok) {
        await loadData()
        setEditingBusiness(null)
        alert('Business updated successfully!')
      } else {
        alert('Failed to update business')
      }
    } catch (error) {
      console.error('Error updating business:', error)
      alert('Error updating business')
    } finally {
      setActionLoading(null)
    }
  }

  const handleDeleteBusiness = async (businessId: string) => {
    if (!confirm('Are you sure you want to delete this business? This action cannot be undone.')) {
      return
    }

    setActionLoading(businessId)
    try {
      const response = await fetch(`/api/admin/businesses/${businessId}`, {
        method: 'DELETE'
      })

      if (response.ok) {
        await loadData()
        alert('Business deleted successfully!')
      } else {
        alert('Failed to delete business')
      }
    } catch (error) {
      console.error('Error deleting business:', error)
      alert('Error deleting business')
    } finally {
      setActionLoading(null)
    }
  }

  const handleSubmissionAction = async (submissionId: string, action: 'approve' | 'deny') => {
    setActionLoading(submissionId)
    
    try {
      const response = await fetch(`/api/admin/submissions/${submissionId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action })
      })

      if (response.ok) {
        await loadData()
        alert(`Submission ${action}d successfully!`)
      } else {
        alert(`Failed to ${action} submission`)
      }
    } catch (error) {
      console.error(`Error ${action}ing submission:`, error)
      alert(`Error ${action}ing submission`)
    } finally {
      setActionLoading(null)
    }
  }

  const handleChangeRequestAction = async (changeRequestId: string, action: 'approve' | 'deny') => {
    setActionLoading(changeRequestId)
    
    try {
      const response = await fetch(`/api/change-requests/${changeRequestId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action })
      })

      if (response.ok) {
        await loadData()
        alert(`Change request ${action}d successfully!`)
      } else {
        alert(`Failed to ${action} change request`)
      }
    } catch (error) {
      console.error(`Error ${action}ing change request:`, error)
      alert(`Error ${action}ing change request`)
    } finally {
      setActionLoading(null)
    }
  }

  const handleEmailChange = async () => {
    if (!newEmail) {
      alert('Please enter a new email')
      return
    }

    try {
      console.log('Updating email to:', newEmail)
      const response = await fetch('/api/admin/settings/email', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: newEmail })
      })

      console.log('Response status:', response.status)
      
      if (response.ok) {
        const result = await response.json()
        console.log('Email update result:', result)
        alert('Email updated successfully!')
        setNewEmail('')
        // Refresh session data
        window.location.reload()
      } else {
        const error = await response.json().catch(() => ({ error: 'Unknown error' }))
        console.error('Email update failed:', error)
        alert('Failed to update email: ' + (error.error || 'Unknown error'))
      }
    } catch (error) {
      console.error('Error updating email:', error)
      alert('Error updating email: ' + (error instanceof Error ? error.message : 'Unknown error'))
    }
  }

  const handlePasswordChange = async () => {
    if (!newPassword || !confirmPassword) {
      alert('Please fill in both password fields')
      return
    }

    if (newPassword !== confirmPassword) {
      alert('Passwords do not match')
      return
    }

    if (newPassword.length < 6) {
      alert('Password must be at least 6 characters')
      return
    }

    try {
      console.log('Updating password...')
      const response = await fetch('/api/admin/settings/password', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password: newPassword })
      })

      console.log('Password update response status:', response.status)

      if (response.ok) {
        const result = await response.json()
        console.log('Password update result:', result)
        alert('Password updated successfully!')
        setNewPassword('')
        setConfirmPassword('')
      } else {
        const error = await response.json().catch(() => ({ error: 'Unknown error' }))
        console.error('Password update failed:', error)
        alert('Failed to update password: ' + (error.error || 'Unknown error'))
      }
    } catch (error) {
      console.error('Error updating password:', error)
      alert('Error updating password: ' + (error instanceof Error ? error.message : 'Unknown error'))
    }
  }

  const handleSpreadsheetUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return

    const fileName = file.name.toLowerCase()
    const isExcel = fileName.endsWith('.xlsx') || fileName.endsWith('.xls')
    const isCSV = fileName.endsWith('.csv')

    if (!isExcel && !isCSV) {
      alert('Please select an Excel file (.xlsx or .xls) or CSV file (.csv)')
      return
    }

    setUploadLoading(true)
    try {
      let jsonData: any[] = []

      if (isCSV) {
        // Parse CSV file
        const text = await file.text()
        const Papa = await import('papaparse')
        
        const parseResult = Papa.parse(text, {
          header: true,
          skipEmptyLines: true,
          transformHeader: (header: string) => header.trim()
        })
        
        if (parseResult.errors && parseResult.errors.length > 0) {
          console.warn('CSV parsing warnings:', parseResult.errors)
        }
        
        jsonData = parseResult.data || []
      } else {
        // Parse Excel file
        const arrayBuffer = await file.arrayBuffer()
        const XLSX = await import('xlsx')
        const workbook = XLSX.read(arrayBuffer, { type: 'array' })
        
        // Get the first worksheet
        const worksheetName = workbook.SheetNames[0]
        const worksheet = workbook.Sheets[worksheetName]
        
        // Convert to JSON
        jsonData = XLSX.utils.sheet_to_json(worksheet) || []
      }
      
      if (!jsonData || jsonData.length === 0) {
        alert('No data found in the file')
        return
      }

      // Send parsed data to API
      const formData = new FormData()
      formData.append('data', JSON.stringify(jsonData))

      const response = await fetch('/api/admin/upload-spreadsheet', {
        method: 'POST',
        body: formData
      })

      if (response.ok) {
        const result = await response.json()
        await loadData()
        
        let message = result.summary || 'File processed successfully!'
        if (result.errors && result.errors.length > 0) {
          message += '\n\nErrors:\n' + result.errors.slice(0, 5).join('\n')
          if (result.errors.length > 5) {
            message += '\n... and ' + (result.errors.length - 5) + ' more errors'
          }
        }
        if (result.warnings && result.warnings.length > 0) {
          message += '\n\nWarnings:\n' + result.warnings.slice(0, 3).join('\n')
          if (result.warnings.length > 3) {
            message += '\n... and ' + (result.warnings.length - 3) + ' more warnings'
          }
        }
        
        alert(message)
      } else {
        const error = await response.json()
        alert('Failed to upload file: ' + (error.error || 'Unknown error'))
      }
    } catch (error) {
      console.error('Error uploading file:', error)
      alert('Error uploading file: ' + (error instanceof Error ? error.message : 'Unknown error'))
    } finally {
      setUploadLoading(false)
      event.target.value = '' // Reset file input
    }
  }

  const handleSpreadsheetDownload = async () => {
    try {
      const response = await fetch('/api/admin/export-businesses')
      if (response.ok) {
        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.style.display = 'none'
        a.href = url
        a.download = 'businesses.xlsx'
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
      } else {
        alert('Failed to download spreadsheet')
      }
    } catch (error) {
      console.error('Error downloading spreadsheet:', error)
      alert('Error downloading spreadsheet')
    }
  }

  const handleDeleteAllData = async () => {
    // First confirmation
    const firstConfirm = window.confirm(
      '⚠️ WARNING: This will permanently delete ALL data including:\n\n' +
      '• All approved business listings\n' +
      '• All pending submissions\n' +
      '• All change requests\n\n' +
      'This action cannot be undone!\n\n' +
      'Are you sure you want to continue?'
    )
    
    if (!firstConfirm) return

    // Second confirmation
    const secondConfirm = window.confirm(
      '🚨 FINAL WARNING 🚨\n\n' +
      'You are about to DELETE ALL DATA from the database.\n\n' +
      'Type "DELETE" in your mind and click OK if you are absolutely certain.\n\n' +
      'This will remove everything and cannot be reversed!'
    )
    
    if (!secondConfirm) return

    setDeleteAllLoading(true)
    try {
      const response = await fetch('/api/admin/bulk-delete-all', {
        method: 'DELETE'
      })

      if (response.ok) {
        const result = await response.json()
        await loadData()
        alert('All data has been successfully deleted.\n\n' + result.message)
      } else {
        const error = await response.json()
        alert('Failed to delete all data: ' + (error.error || 'Unknown error'))
      }
    } catch (error) {
      console.error('Error deleting all data:', error)
      alert('Error deleting all data: ' + (error instanceof Error ? error.message : 'Unknown error'))
    } finally {
      setDeleteAllLoading(false)
    }
  }

  if (status === 'loading') {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin" />
      </div>
    )
  }

  if (status === 'unauthenticated') {
    return (
      <div className="min-h-screen bg-background">
        <Header />
        <div className="flex items-center justify-center py-20">
          <Card className="w-full max-w-md">
            <CardHeader>
              <CardTitle>Admin Access Required</CardTitle>
              <CardDescription>Please sign in to access the admin dashboard</CardDescription>
            </CardHeader>
            <CardContent>
              <Button onClick={() => signIn()} className="w-full">
                Sign In
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    )
  }

  if (session?.user?.role !== 'admin' && session?.user?.role !== 'moderator') {
    return (
      <div className="min-h-screen bg-background">
        <Header />
        <div className="flex items-center justify-center py-20">
          <Card className="w-full max-w-md">
            <CardHeader>
              <CardTitle>Access Denied</CardTitle>
              <CardDescription>You don't have moderator or admin privileges</CardDescription>
            </CardHeader>
          </Card>
        </div>
      </div>
    )
  }

  const pendingSubmissions = submissions.filter(s => s?.status === 'pending')
  const pendingChangeRequests = changeRequests.filter(c => c?.status === 'pending')

  return (
    <div className="min-h-screen bg-background">
      <Header />
      <main className="py-12 px-4">
        <div className="container mx-auto max-w-6xl">
          <div className="mb-8">
            <h1 className="text-3xl md:text-4xl font-bold mb-4">
              {session?.user?.role === 'moderator' ? 'Moderator Dashboard' : 'Admin Dashboard'}
            </h1>
            <p className="text-gray-600 text-lg">
              Logged in as: {session.user.email}
            </p>
            {session?.user?.role === 'admin' && (
              <a href="/admin/stats" className="mt-3 inline-flex items-center rounded-full border border-border px-4 py-1.5 text-sm font-medium hover:border-primary hover:text-primary">Site stats: visits, searches, clicks →</a>
            )}
          </div>

          {/* Stats Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium">Pending Listings</CardTitle>
                <FileText className="h-4 w-4 text-[#0078FF]" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{pendingSubmissions.length}</div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium">Pending Changes</CardTitle>
                <Clock className="h-4 w-4 text-[#0078FF]" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{pendingChangeRequests.length}</div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium">Total Listings</CardTitle>
                <Database className="h-4 w-4 text-[#0078FF]" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{businesses.length}</div>
              </CardContent>
            </Card>
          </div>

          <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-4">
            <div className="overflow-x-auto">
              <TabsList className={`grid ${session?.user?.role === 'admin' ? 'grid-cols-5' : 'grid-cols-4'} w-max min-w-full md:w-full`}>
                <TabsTrigger value="pending-listings" className="text-xs sm:text-sm whitespace-nowrap px-3">Pending Listings</TabsTrigger>
                <TabsTrigger value="pending-changes" className="text-xs sm:text-sm whitespace-nowrap px-3">Pending Changes</TabsTrigger>
                <TabsTrigger value="current-listings" className="text-xs sm:text-sm whitespace-nowrap px-3">Current Listings</TabsTrigger>
                <TabsTrigger value="settings" className="text-xs sm:text-sm whitespace-nowrap px-3">Settings</TabsTrigger>
                {session?.user?.role === 'admin' && (
                  <TabsTrigger value="data" className="text-xs sm:text-sm whitespace-nowrap px-3">Data</TabsTrigger>
                )}
              </TabsList>
            </div>

            {/* Pending Listings Tab */}
            <TabsContent value="pending-listings" className="space-y-4">
              <h2 className="text-2xl font-bold">Pending Submissions ({pendingSubmissions.length})</h2>
              
              {loading ? (
                <div className="flex justify-center items-center py-20">
                  <Loader2 className="h-8 w-8 animate-spin text-[#0078FF]" />
                </div>
              ) : pendingSubmissions.length === 0 ? (
                <Card>
                  <CardContent className="pt-6">
                    <div className="text-center text-gray-500">
                      No pending submissions.
                    </div>
                  </CardContent>
                </Card>
              ) : (
                pendingSubmissions.map((submission) => (
                  <Card key={submission.id}>
                    <CardHeader>
                      <CardTitle className="text-lg">{submission.name}</CardTitle>
                      <CardDescription>
                        {submission.country?.name} • {submission.category} • {fmtDate(submission.createdAt)}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div>
                        <strong>Lightning: </strong>
                        {submission.lightningAccepted ? 'Yes' : 'No'}
                      </div>
                      
                      {submission.website && (
                        <div>
                          <strong>Website: </strong>
                          <a 
                            href={submission.website} 
                            target="_blank" 
                            rel="noopener noreferrer" 
                            className="text-blue-600 hover:underline break-all"
                            style={{ wordBreak: 'break-all', overflowWrap: 'anywhere' }}
                          >
                            {submission.website}
                          </a>
                        </div>
                      )}
                      
                      {submission.description && (
                        <div>
                          <strong>Description: </strong>
                          {submission.description}
                        </div>
                      )}

                      <div className="flex gap-2 pt-4">
                        <Button
                          onClick={() => handleSubmissionAction(submission.id, 'approve')}
                          disabled={actionLoading === submission.id}
                          className="flex-1"
                        >
                          {actionLoading === submission.id ? (
                            <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          ) : (
                            <CheckCircle className="h-4 w-4 mr-2" />
                          )}
                          Approve
                        </Button>
                        
                        <Button
                          variant="destructive"
                          onClick={() => handleSubmissionAction(submission.id, 'deny')}
                          disabled={actionLoading === submission.id}
                          className="flex-1"
                        >
                          {actionLoading === submission.id ? (
                            <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          ) : (
                            <XCircle className="h-4 w-4 mr-2" />
                          )}
                          Deny
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                ))
              )}
            </TabsContent>

            {/* Pending Changes Tab */}
            <TabsContent value="pending-changes" className="space-y-4">
              <h2 className="text-2xl font-bold">Pending Changes ({pendingChangeRequests.length})</h2>
              
              {loading ? (
                <div className="flex justify-center items-center py-20">
                  <Loader2 className="h-8 w-8 animate-spin text-[#0078FF]" />
                </div>
              ) : pendingChangeRequests.length === 0 ? (
                <Card>
                  <CardContent className="pt-6">
                    <div className="text-center text-gray-500">
                      No pending change requests.
                    </div>
                  </CardContent>
                </Card>
              ) : (
                pendingChangeRequests.map((changeRequest) => (
                  <Card key={changeRequest.id} className={changeRequest.requestType === 'deletion' ? 'border-red-200 dark:border-red-800' : ''}>
                    <CardHeader>
                      <CardTitle className="text-lg flex items-center gap-2">
                        {changeRequest.requestType === 'deletion' ? (
                          <>
                            <Trash2 className="h-5 w-5 text-red-500" />
                            Deletion Request for: {changeRequest.business?.name}
                          </>
                        ) : (
                          <>
                            Changes for: {changeRequest.business?.name}
                          </>
                        )}
                      </CardTitle>
                      <CardDescription>
                        Requested on {fmtDate(changeRequest.createdAt)}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {/* Reason for change/deletion */}
                      <div>
                        <strong>Reason for {changeRequest.requestType === 'deletion' ? 'Deletion' : 'Change'}:</strong>
                        <div className="mt-2 p-3 bg-gray-50 dark:bg-gray-800 rounded-md">
                          <p className="text-sm">{changeRequest.reason}</p>
                        </div>
                      </div>

                      {/* Show proposed changes for change requests, or business details for deletion requests */}
                      {changeRequest.requestType === 'deletion' ? (
                        <div>
                          <strong>Business Information:</strong>
                          <div className="mt-2 p-3 bg-red-50 dark:bg-red-900/20 rounded-md border border-red-200 dark:border-red-800">
                            <div className="space-y-2">
                              <div><span className="text-sm font-medium">Name:</span> <span className="text-sm">{changeRequest.originalName}</span></div>
                              <div><span className="text-sm font-medium">Category:</span> <span className="text-sm">{changeRequest.originalCategory || 'None'}</span></div>
                              <div><span className="text-sm font-medium">Country:</span> <span className="text-sm">{changeRequest.originalCountry.name}</span></div>
                              <div><span className="text-sm font-medium">Website:</span> <span className="text-sm">{changeRequest.originalWebsite || 'None'}</span></div>
                              <div><span className="text-sm font-medium">Lightning Accepted:</span> <span className="text-sm">{changeRequest.originalLightningAccepted ? 'Yes' : 'No'}</span></div>
                              {changeRequest.originalDescription && (
                                <div><span className="text-sm font-medium">Description:</span> <span className="text-sm">{changeRequest.originalDescription}</span></div>
                              )}
                            </div>
                            <div className="mt-3 p-2 bg-red-100 dark:bg-red-900/40 rounded text-center">
                              <p className="text-sm font-medium text-red-800 dark:text-red-200">⚠️ This business will be permanently deleted if approved</p>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div>
                          <strong>Proposed Changes:</strong>
                          <div className="mt-2 space-y-2">
                            {changeRequest.proposedName && changeRequest.proposedName !== changeRequest.originalName && (
                              <div className="p-2 bg-blue-50 dark:bg-blue-900/20 rounded">
                                <span className="text-sm font-medium">Name: </span>
                                <span className="text-sm line-through text-red-600">{changeRequest.originalName}</span>
                                <span className="text-sm text-green-600"> → {changeRequest.proposedName}</span>
                              </div>
                            )}
                            {changeRequest.proposedCategory && changeRequest.proposedCategory !== changeRequest.originalCategory && (
                              <div className="p-2 bg-blue-50 dark:bg-blue-900/20 rounded">
                                <span className="text-sm font-medium">Category: </span>
                                <span className="text-sm line-through text-red-600">{changeRequest.originalCategory || 'None'}</span>
                                <span className="text-sm text-green-600"> → {changeRequest.proposedCategory}</span>
                              </div>
                            )}
                            {changeRequest.proposedCountry && changeRequest.proposedCountryId !== changeRequest.originalCountryId && (
                              <div className="p-2 bg-blue-50 dark:bg-blue-900/20 rounded">
                                <span className="text-sm font-medium">Country: </span>
                                <span className="text-sm line-through text-red-600">{changeRequest.originalCountry.name}</span>
                                <span className="text-sm text-green-600"> → {changeRequest.proposedCountry?.name}</span>
                              </div>
                            )}
                            {changeRequest.proposedWebsite && changeRequest.proposedWebsite !== changeRequest.originalWebsite && (
                              <div className="p-2 bg-blue-50 dark:bg-blue-900/20 rounded">
                                <span className="text-sm font-medium">Website: </span>
                                <span className="text-sm line-through text-red-600">{changeRequest.originalWebsite || 'None'}</span>
                                <span className="text-sm text-green-600"> → {changeRequest.proposedWebsite}</span>
                              </div>
                            )}
                            {changeRequest.proposedDescription && changeRequest.proposedDescription !== changeRequest.originalDescription && (
                              <div className="p-2 bg-blue-50 dark:bg-blue-900/20 rounded">
                                <span className="text-sm font-medium">Description: </span>
                                <div className="mt-1">
                                  <div className="text-sm line-through text-red-600 mb-1">
                                    {changeRequest.originalDescription || 'None'}
                                  </div>
                                  <div className="text-sm text-green-600">
                                    {changeRequest.proposedDescription}
                                  </div>
                                </div>
                              </div>
                            )}
                            {/* Show if no changes detected */}
                            {!changeRequest.proposedName && 
                             !changeRequest.proposedCategory && 
                             !changeRequest.proposedCountry && 
                             !changeRequest.proposedWebsite && 
                             !changeRequest.proposedDescription && (
                              <div className="p-2 bg-yellow-50 dark:bg-yellow-900/20 rounded">
                                <p className="text-sm text-yellow-800 dark:text-yellow-200">
                                  No specific changes detected, but user provided a reason above.
                                </p>
                              </div>
                            )}
                          </div>
                        </div>
                      )}

                      {/* Mobile-responsive buttons */}
                      <div className="flex flex-col sm:flex-row gap-2 pt-4">
                        <Button
                          onClick={() => handleChangeRequestAction(changeRequest.id, 'approve')}
                          disabled={actionLoading === changeRequest.id}
                          className="flex-1 min-h-[44px]" // Ensure minimum touch target
                        >
                          {actionLoading === changeRequest.id ? (
                            <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          ) : (
                            <CheckCircle className="h-4 w-4 mr-2" />
                          )}
                          <span className="text-sm">{changeRequest.requestType === 'deletion' ? 'Approve Deletion' : 'Approve Changes'}</span>
                        </Button>
                        
                        <Button
                          variant="destructive"
                          onClick={() => handleChangeRequestAction(changeRequest.id, 'deny')}
                          disabled={actionLoading === changeRequest.id}
                          className="flex-1 min-h-[44px]" // Ensure minimum touch target
                        >
                          {actionLoading === changeRequest.id ? (
                            <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          ) : (
                            <XCircle className="h-4 w-4 mr-2" />
                          )}
                          <span className="text-sm">{changeRequest.requestType === 'deletion' ? 'Deny Deletion' : 'Deny Changes'}</span>
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                ))
              )}
            </TabsContent>

            {/* Current Listings Tab */}
            <TabsContent value="current-listings" className="space-y-4">
              <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
                <h2 className="text-2xl font-bold">Current Listings ({getFilteredBusinesses().length})</h2>
                
                {/* Clear filters button */}
                {(searchQuery || selectedCountry || selectedCategory) && (
                  <Button 
                    variant="outline" 
                    size="sm"
                    onClick={() => {
                      setSearchQuery('')
                      setSelectedCountry('')
                      setSelectedCategory('')
                    }}
                  >
                    Clear Filters
                  </Button>
                )}
              </div>

              {/* Filter Section */}
              <Card>
                <CardContent className="pt-6">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    {/* Search Bar */}
                    <div className="space-y-2">
                      <Label htmlFor="search">Search Listings</Label>
                      <div className="relative">
                        <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-gray-400" />
                        <Input
                          id="search"
                          placeholder="Search by name, description, or website..."
                          value={searchQuery}
                          onChange={(e) => setSearchQuery(e.target.value)}
                          className="pl-10"
                        />
                      </div>
                    </div>

                    {/* Country Filter */}
                    <div className="space-y-2">
                      <Label htmlFor="country-filter">Filter by Country</Label>
                      <Select value={selectedCountry} onValueChange={setSelectedCountry}>
                        <SelectTrigger>
                          <SelectValue placeholder="All countries" />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">All Countries</SelectItem>
                          {getUniqueCountries().map((country) => (
                            <SelectItem key={country.name} value={country.name}>
                              <div className="flex items-center gap-2">
                                {country.flagUrl && (
                                  <div className="w-4 h-3 flex-shrink-0 overflow-hidden rounded-sm bg-gray-200">
                                    <img 
                                      src={country.flagUrl} 
                                      alt={`${country.name} flag`}
                                      className="w-full h-full object-cover"
                                    />
                                  </div>
                                )}
                                {country.name}
                              </div>
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>

                    {/* Category Filter */}
                    <div className="space-y-2">
                      <Label htmlFor="category-filter">Filter by Category</Label>
                      <Select value={selectedCategory} onValueChange={setSelectedCategory}>
                        <SelectTrigger>
                          <SelectValue placeholder="All categories" />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">All Categories</SelectItem>
                          {getUniqueCategories().map((category) => (
                            <SelectItem key={category} value={category}>
                              {category === 'none' ? 'No Category' : category}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                </CardContent>
              </Card>
              
              {loading ? (
                <div className="flex justify-center items-center py-20">
                  <Loader2 className="h-8 w-8 animate-spin text-[#0078FF]" />
                </div>
              ) : businesses.length === 0 ? (
                <Card>
                  <CardContent className="pt-6">
                    <div className="text-center text-gray-500">
                      No business listings found.
                    </div>
                  </CardContent>
                </Card>
              ) : (
                <div className="space-y-4">
                  {getFilteredBusinesses().length === 0 ? (
                    <Card>
                      <CardContent className="pt-6">
                        <div className="text-center text-gray-500">
                          {searchQuery || selectedCountry || selectedCategory 
                            ? 'No listings match the current filters.' 
                            : 'No business listings found.'}
                        </div>
                      </CardContent>
                    </Card>
                  ) : (
                    getFilteredBusinesses().map((business) => (
                    <Card key={business.id}>
                      <CardHeader>
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                          <div className="flex-1">
                            <div className="flex items-center gap-3 mb-2">
                              {/* Country Flag */}
                              {business.country?.flagUrl && (
                                <div className="w-6 h-4 flex-shrink-0 overflow-hidden rounded-sm bg-gray-200 dark:bg-gray-700">
                                  <img 
                                    src={business.country.flagUrl} 
                                    alt={`${business.country.name} flag`}
                                    className="w-full h-full object-cover"
                                    onError={(e) => {
                                      e.currentTarget.style.display = 'none'
                                    }}
                                  />
                                </div>
                              )}
                              <CardTitle className="text-lg">{business.name}</CardTitle>
                            </div>
                            <CardDescription>
                              {business.category && <span className="mr-3">🏷️ {business.category}</span>}
                              {business.country && <span>📍 {business.country.name}</span>}
                            </CardDescription>
                          </div>
                          <div className="flex gap-2">
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleEditBusiness(business)}
                              className="min-h-[40px] px-4"
                            >
                              <Edit className="h-4 w-4 mr-2" />
                              <span>Edit</span>
                            </Button>
                            <Button
                              variant="destructive"
                              size="sm"
                              onClick={() => handleDeleteBusiness(business.id)}
                              disabled={actionLoading === business.id}
                              className="min-h-[40px] px-4"
                            >
                              {actionLoading === business.id ? (
                                <Loader2 className="h-4 w-4 animate-spin mr-2" />
                              ) : (
                                <Trash2 className="h-4 w-4 mr-2" />
                              )}
                              <span>Delete</span>
                            </Button>
                          </div>
                        </div>
                      </CardHeader>
                      <CardContent>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                          <div>
                            <strong>Lightning Accepted:</strong> {business.lightningAccepted ? '✅ Yes' : '❌ No'}
                          </div>
                          {business.website && (
                            <div>
                              <strong>Website:</strong> 
                              <a 
                                href={business.website} 
                                target="_blank" 
                                rel="noopener noreferrer" 
                                className="text-blue-600 hover:underline ml-1 break-all"
                                style={{ wordBreak: 'break-all', overflowWrap: 'anywhere' }}
                              >
                                {business.website}
                              </a>
                            </div>
                          )}
                          {business.description && (
                            <div className="md:col-span-2">
                              <strong>Description:</strong>
                              <p className="mt-1 text-gray-600 dark:text-gray-300">{business.description}</p>
                            </div>
                          )}
                          <div>
                            <strong>Created:</strong> {fmtDate(business.createdAt)}
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                    ))
                  )}
                </div>
              )}
            </TabsContent>

            {/* Settings Tab */}
            <TabsContent value="settings" className="space-y-6">
              <div className="flex justify-between items-center">
                <h2 className="text-2xl font-bold">
                  {session?.user?.role === 'admin' ? 'User Management' : 'Account Settings'}
                </h2>
                {session?.user?.role === 'admin' && (
                  <div className="flex gap-2">
                    <Button 
                      variant="outline" 
                      onClick={loadModerators}
                      disabled={loadingModerators}
                    >
                      {loadingModerators ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          Loading...
                        </>
                      ) : (
                        'Refresh Moderators'
                      )}
                    </Button>
                    <Button 
                      variant="outline" 
                      onClick={loadAdminUsers}
                      disabled={loadingAdminUsers}
                    >
                      {loadingAdminUsers ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          Loading...
                        </>
                      ) : (
                        'Refresh Admins'
                      )}
                    </Button>
                  </div>
                )}
              </div>

              {/* Moderator Management - Admin Only */}
              {session?.user?.role === 'admin' && (
                <>
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Settings className="h-5 w-5" />
                        Moderator Management
                      </CardTitle>
                      <CardDescription>
                        Add or remove moderators who can manage listings but not perform admin actions
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      {/* Add New Moderator */}
                      <div className="space-y-4 mb-6">
                        <h3 className="text-lg font-medium">Add New Moderator</h3>
                        <div className="flex gap-2">
                          <Input
                            placeholder="Enter user email to promote to moderator"
                            value={newModeratorEmail}
                            onChange={(e) => setNewModeratorEmail(e.target.value)}
                            className="flex-1"
                          />
                          <Button 
                            onClick={handleAddModerator}
                            disabled={addingModerator || !newModeratorEmail}
                          >
                            {addingModerator ? (
                              <>
                                <Loader2 className="h-4 w-4 animate-spin mr-2" />
                                Adding...
                              </>
                            ) : (
                              'Add Moderator'
                            )}
                          </Button>
                        </div>
                      </div>

                      {/* Current Moderators List */}
                      <div className="space-y-4">
                        <h3 className="text-lg font-medium">Current Moderators ({moderators.length})</h3>
                        {loadingModerators ? (
                          <div className="flex items-center justify-center py-8">
                            <Loader2 className="h-6 w-6 animate-spin" />
                            <span className="ml-2">Loading moderators...</span>
                          </div>
                        ) : moderators.length === 0 ? (
                          <div className="text-center text-gray-500 py-8">
                            No moderators found. Click "Refresh Moderators" to load users.
                          </div>
                        ) : (
                          <div className="space-y-2">
                            {moderators.map((moderator) => (
                              <div 
                                key={moderator.id}
                                className="p-3 rounded-lg border bg-yellow-50 border-yellow-200 dark:bg-yellow-900/20 dark:border-yellow-800"
                              >
                                <div className="flex items-center justify-between">
                                  <div className="flex-1">
                                    <div className="flex items-center gap-2">
                                      <h4 className="font-medium">{moderator.email}</h4>
                                      <span className="px-2 py-1 text-xs bg-yellow-500 text-white rounded-full">
                                        Moderator
                                      </span>
                                    </div>
                                    {moderator.name && (
                                      <p className="text-sm text-gray-600 dark:text-gray-300 mt-1">
                                        Name: {moderator.name}
                                      </p>
                                    )}
                                    <div className="flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-4 mt-2 text-sm text-gray-500 dark:text-gray-400">
                                      <span>Added: {fmtDate(moderator.createdAt)}</span>
                                      <span>Sessions: {moderator.activeSessions}</span>
                                    </div>
                                  </div>
                                  <Button
                                    variant="destructive"
                                    size="sm"
                                    onClick={() => handleRemoveModerator(moderator.id, moderator.email)}
                                  >
                                    Remove
                                  </Button>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                </>
              )}

              {/* Admin Users List - Admin Only */}
              {session?.user?.role === 'admin' && (
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Settings className="h-5 w-5" />
                      Current Admin Users
                    </CardTitle>
                    <CardDescription>
                      All users with administrative privileges
                    </CardDescription>
                  </CardHeader>
                <CardContent>
                  {loadingAdminUsers ? (
                    <div className="flex items-center justify-center py-8">
                      <Loader2 className="h-6 w-6 animate-spin" />
                      <span className="ml-2">Loading admin users...</span>
                    </div>
                  ) : adminUsers.length === 0 ? (
                    <div className="text-center text-gray-500 py-8">
                      No admin users found. Click "Refresh Admin List" to load users.
                    </div>
                  ) : (
                    <div className="space-y-4">
                      {adminUsers.map((user) => (
                        <div 
                          key={user.id}
                          className={`p-4 rounded-lg border ${
                            user.isCurrentUser 
                              ? 'bg-blue-50 border-blue-200 dark:bg-blue-900/20 dark:border-blue-800' 
                              : 'bg-gray-50 dark:bg-gray-800'
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex-1">
                              <div className="flex items-center gap-2">
                                <h3 className="font-medium">{user.email}</h3>
                                {user.isCurrentUser && (
                                  <span className="px-2 py-1 text-xs bg-blue-500 text-white rounded-full">
                                    You
                                  </span>
                                )}
                              </div>
                              {user.name && (
                                <p className="text-sm text-gray-600 dark:text-gray-300 mt-1">
                                  Name: {user.name}
                                </p>
                              )}
                              <div className="flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-4 mt-2 text-sm text-gray-500 dark:text-gray-400">
                                <span>Created: {fmtDate(user.createdAt)}</span>
                                <span>Last Updated: {fmtDate(user.updatedAt)}</span>
                                <span>Sessions: {user.activeSessions}</span>
                              </div>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
                </Card>
              )}
              
              {/* Account Settings - Available to both Admin and Moderator */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <Card>
                  <CardHeader>
                    <CardTitle>Change Email</CardTitle>
                    <CardDescription>
                      Update your email address
                      <br />
                      <span className="text-sm text-gray-500">Current: {session?.user?.email}</span>
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div>
                      <Label htmlFor="new-email">New Email Address</Label>
                      <Input
                        id="new-email"
                        type="email"
                        value={newEmail}
                        onChange={(e) => setNewEmail(e.target.value)}
                        placeholder="Enter new email address"
                      />
                    </div>
                    <Button 
                      onClick={handleEmailChange} 
                      disabled={!newEmail || newEmail === session?.user?.email}
                      className="w-full"
                    >
                      Update Email
                    </Button>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Change Password</CardTitle>
                    <CardDescription>Update your password (minimum 6 characters)</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div>
                      <Label htmlFor="new-password">New Password</Label>
                      <Input
                        id="new-password"
                        type="password"
                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                        placeholder="Enter new password (min 6 chars)"
                        minLength={6}
                      />
                    </div>
                    <div>
                      <Label htmlFor="confirm-password">Confirm New Password</Label>
                      <Input
                        id="confirm-password"
                        type="password"
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        placeholder="Confirm new password"
                      />
                    </div>
                    <Button 
                      onClick={handlePasswordChange} 
                      disabled={!newPassword || !confirmPassword || newPassword !== confirmPassword || newPassword.length < 6}
                      className="w-full"
                    >
                      Update Password
                    </Button>
                  </CardContent>
                </Card>
              </div>

              {/* Logout Section */}
              <Card className="border-red-200 dark:border-red-800">
                <CardHeader>
                  <CardTitle className="text-red-600 dark:text-red-400">Logout</CardTitle>
                  <CardDescription>Sign out of your account</CardDescription>
                </CardHeader>
                <CardContent>
                  <Button 
                    variant="destructive" 
                    onClick={() => signOut({ callbackUrl: '/' })}
                    className="w-full sm:w-auto"
                  >
                    <LogOut className="h-4 w-4 mr-2" />
                    Sign Out
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            {/* Data Tab - Admin Only */}
            {session?.user?.role === 'admin' && (
              <TabsContent value="data" className="space-y-4">
              <h2 className="text-2xl font-bold">Data Management</h2>
              
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Upload className="h-5 w-5" />
                      Upload File
                    </CardTitle>
                    <CardDescription>
                      Upload an Excel file (.xlsx, .xls) or CSV file (.csv) to automatically approve and add all listings
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="space-y-4">
                      <div>
                        <Label htmlFor="spreadsheet-upload">Select Excel or CSV File</Label>
                        <Input
                          id="spreadsheet-upload"
                          type="file"
                          accept=".xlsx,.xls,.csv"
                          onChange={handleSpreadsheetUpload}
                          disabled={uploadLoading}
                        />
                      </div>
                      {uploadLoading && (
                        <div className="flex items-center gap-2 text-blue-600">
                          <Loader2 className="h-4 w-4 animate-spin" />
                          <span>Uploading and processing...</span>
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Download className="h-5 w-5" />
                      Download Spreadsheet
                    </CardTitle>
                    <CardDescription>
                      Export all current listings to an Excel file
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Button onClick={handleSpreadsheetDownload} className="w-full">
                      <Download className="h-4 w-4 mr-2" />
                      Download All Listings
                    </Button>
                  </CardContent>
                </Card>

                <Card className="border-red-200 dark:border-red-800">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-red-600 dark:text-red-400">
                      <Trash2 className="h-5 w-5" />
                      Delete All Data
                    </CardTitle>
                    <CardDescription className="text-red-500 dark:text-red-400">
                      Permanently remove all businesses, submissions, and change requests from the database
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Button 
                      onClick={handleDeleteAllData} 
                      variant="destructive" 
                      className="w-full"
                      disabled={deleteAllLoading}
                    >
                      {deleteAllLoading ? (
                        <>
                          <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                          Deleting...
                        </>
                      ) : (
                        <>
                          <Trash2 className="h-4 w-4 mr-2" />
                          Delete All Data
                        </>
                      )}
                    </Button>
                  </CardContent>
                </Card>
              </div>
            </TabsContent>
            )}
          </Tabs>
        </div>
      </main>

      {/* Edit Business Modal */}
      {editingBusiness && (
        <Dialog open={!!editingBusiness} onOpenChange={() => setEditingBusiness(null)}>
          <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle>Edit Business</DialogTitle>
              <DialogDescription>
                Update the information for {editingBusiness.name}
              </DialogDescription>
            </DialogHeader>

            <EditBusinessForm
              business={editingBusiness}
              countries={countries}
              loadingCountries={loadingCountries}
              onUpdate={handleUpdateBusiness}
              onCancel={() => setEditingBusiness(null)}
              isLoading={actionLoading === editingBusiness.id}
            />
          </DialogContent>
        </Dialog>
      )}
    </div>
  )
}

// Edit Business Form Component
interface EditBusinessFormProps {
  business: Business
  countries: any[]
  loadingCountries: boolean
  onUpdate: (data: any) => void
  onCancel: () => void
  isLoading: boolean
}

function EditBusinessForm({ business, countries, loadingCountries, onUpdate, onCancel, isLoading }: EditBusinessFormProps) {
  const [name, setName] = useState(business?.name || '')
  const [category, setCategory] = useState(business?.category || 'none')
  const [countryId, setCountryId] = useState(business?.countryId || business?.country?.id || '')
  const [website, setWebsite] = useState(business?.website || '')
  const [description, setDescription] = useState(business?.description || '')
  const [lightningAccepted, setLightningAccepted] = useState(business?.lightningAccepted || false)

  // Log the business data for debugging
  console.log('EditBusinessForm initialized with business:', business)
  console.log('Countries available:', countries.length, countries.slice(0, 3))

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    
    try {
      if (!name.trim()) {
        alert('Business name is required.')
        return
      }

      if (!countryId) {
        alert('Please select a country.')
        return
      }

      const updateData = {
        name: name.trim(),
        category: category === 'none' ? null : category || null,
        countryId,
        website: website.trim() || null,
        description: description.trim() || null,
        lightningAccepted
      }

      console.log('Submitting update with data:', updateData)
      onUpdate(updateData)
    } catch (error) {
      console.error('Error in form submission:', error)
      alert('Error submitting form. Please try again.')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Business Name */}
        <div className="space-y-2">
          <Label htmlFor="name">Business Name *</Label>
          <Input
            id="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Business name"
            required
          />
        </div>

        {/* Category */}
        <div className="space-y-2">
          <Label htmlFor="category">Category</Label>
          <Select value={category} onValueChange={setCategory}>
            <SelectTrigger>
              <SelectValue placeholder="Select category" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">No Category</SelectItem>
              {BUSINESS_CATEGORIES.map((cat) => (
                <SelectItem key={cat} value={cat}>
                  {cat}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Country */}
        <div className="space-y-2">
          <Label htmlFor="country">Country *</Label>
          <Select value={countryId} onValueChange={setCountryId} disabled={loadingCountries}>
            <SelectTrigger>
              <SelectValue placeholder={loadingCountries ? "Loading countries..." : "Select country"} />
            </SelectTrigger>
            <SelectContent>
              {countries.map((country) => (
                <SelectItem key={country.id} value={country.id}>
                  {country.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Lightning Accepted */}
        <div className="space-y-2">
          <Label htmlFor="lightning">Lightning Payments</Label>
          <Select 
            value={lightningAccepted ? 'true' : 'false'} 
            onValueChange={(value) => setLightningAccepted(value === 'true')}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="true">✅ Accepts Lightning</SelectItem>
              <SelectItem value="false">❌ Does not accept Lightning</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {/* Website */}
        <div className="space-y-2 md:col-span-2">
          <Label htmlFor="website">Website</Label>
          <Input
            id="website"
            value={website}
            onChange={(e) => setWebsite(e.target.value)}
            placeholder="https://example.com"
            type="url"
          />
        </div>
      </div>

      {/* Description */}
      <div className="space-y-2">
        <Label htmlFor="description">Description</Label>
        <Textarea
          id="description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Brief description of the business..."
          rows={3}
        />
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel} disabled={isLoading}>
          Cancel
        </Button>
        <Button type="submit" disabled={isLoading}>
          {isLoading ? (
            <>
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              Updating...
            </>
          ) : (
            'Update Business'
          )}
        </Button>
      </DialogFooter>
    </form>
  )
}
