
'use client'

import { useState, useEffect } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Checkbox } from '@/components/ui/checkbox'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from '@/components/ui/alert-dialog'
import { CheckCircle, XCircle, Clock, ExternalLink, Zap, ZapOff, Loader2, Trash2, Search, Trash, Globe, Download, Settings, Edit, Save, X } from 'lucide-react'
import { useToast } from '@/hooks/use-toast'
import Image from 'next/image'
import { SpreadsheetUpload } from '@/components/spreadsheet-upload'
import { AdminSettings } from '@/components/admin-settings'
import { isWorldwide } from '@/lib/country-mapping'
import { signOut } from 'next-auth/react'
import { BUSINESS_CATEGORIES } from '@/lib/constants'

interface Country {
  id: string
  name: string
  code: string
  flagUrl: string
}

interface Submission {
  id: string
  name: string
  lightningAccepted: boolean
  website?: string
  description?: string
  category?: string
  submitterEmail?: string
  status: string
  createdAt: string
  country: {
    id: string
    name: string
    code: string
    flagUrl: string
  }
}

interface Business {
  id: string
  name: string
  lightningAccepted: boolean
  website?: string
  description?: string
  category?: string
  status: string
  createdAt: string
  country: {
    id: string
    name: string
    code: string
    flagUrl: string
  }
}

// Flag component with error handling and worldwide support
function CountryFlag({ country }: { country: { name: string; code: string; flagUrl: string } }) {
  const [hasError, setHasError] = useState(false)
  
  // Check if this is a worldwide entry
  const worldwide = isWorldwide(country.name)
  
  if (worldwide) {
    // Show globe icon for worldwide entries
    return (
      <div className="w-6 h-6 bg-blue-100 rounded-sm flex items-center justify-center">
        <Globe className="h-4 w-4 text-blue-600" />
      </div>
    )
  }
  
  if (hasError) {
    // Fallback to country code display
    return (
      <div className="w-6 h-6 bg-gray-100 rounded-sm flex items-center justify-center text-xs font-semibold text-gray-600 border">
        {country.code}
      </div>
    )
  }

  return (
    <div className="relative w-6 h-6 flex-shrink-0 bg-gray-100 rounded-sm">
      <Image
        src={country.flagUrl}
        alt={`${country.name} flag`}
        fill
        className="object-cover rounded-sm"
        onError={() => setHasError(true)}
        sizes="24px"
      />
    </div>
  )
}

export function AdminDashboard() {
  const [submissions, setSubmissions] = useState<Submission[]>([])
  const [businesses, setBusinesses] = useState<Business[]>([])
  const [countries, setCountries] = useState<Country[]>([])
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState<string | null>(null)
  const [pendingSearchTerm, setPendingSearchTerm] = useState('')
  const [approvedSearchTerm, setApprovedSearchTerm] = useState('')
  const [deniedSearchTerm, setDeniedSearchTerm] = useState('')
  
  // Bulk selection state
  const [selectedPendingIds, setSelectedPendingIds] = useState<Set<string>>(new Set())
  const [selectedApprovedIds, setSelectedApprovedIds] = useState<Set<string>>(new Set())
  const [selectedDeniedIds, setSelectedDeniedIds] = useState<Set<string>>(new Set())
  const [bulkDeleteLoading, setBulkDeleteLoading] = useState(false)
  const [exportLoading, setExportLoading] = useState(false)
  
  // Edit business state
  const [editingBusiness, setEditingBusiness] = useState<Business | null>(null)
  const [editLoading, setEditLoading] = useState(false)
  const [editFormData, setEditFormData] = useState({
    name: '',
    countryId: '',
    lightningAccepted: '',
    website: '',
    description: '',
    category: ''
  })
  const [countrySearch, setCountrySearch] = useState('')
  
  const { toast } = useToast()

  useEffect(() => {
    const loadData = async () => {
      try {
        // Load data with individual error handling
        const [submissionsResult, businessesResult, countriesResult] = await Promise.allSettled([
          fetchSubmissions(),
          fetchBusinesses(),
          fetchCountries()
        ])
        
        // Log any failures for debugging
        if (submissionsResult.status === 'rejected') {
          console.error('Failed to load submissions:', submissionsResult.reason)
        }
        if (businessesResult.status === 'rejected') {
          console.error('Failed to load businesses:', businessesResult.reason)
        }
        if (countriesResult.status === 'rejected') {
          console.error('Failed to load countries:', countriesResult.reason)
        }
      } catch (error) {
        console.error('Error loading data:', error)
      } finally {
        setLoading(false)
      }
    }
    
    loadData()
  }, [])

  // Handle password change - logout user
  const handlePasswordChanged = () => {
    toast({
      title: 'Password Changed',
      description: 'Logging out in 3 seconds...',
    })
    setTimeout(() => {
      signOut({ callbackUrl: '/auth/signin' })
    }, 3000)
  }

  const fetchSubmissions = async () => {
    try {
      const response = await fetch('/api/submissions')
      if (response.ok) {
        const data = await response.json()
        setSubmissions(data)
      }
    } catch (error) {
      console.error('Error fetching submissions:', error)
      toast({
        title: 'Error',
        description: 'Failed to load submissions',
        variant: 'destructive'
      })
    }
  }

  const fetchBusinesses = async () => {
    try {
      const response = await fetch('/api/businesses')
      if (response.ok) {
        const data = await response.json()
        setBusinesses(data)
      }
    } catch (error) {
      console.error('Error fetching businesses:', error)
      toast({
        title: 'Error',
        description: 'Failed to load businesses',
        variant: 'destructive'
      })
    }
  }

  const fetchCountries = async () => {
    try {
      const response = await fetch('/api/countries')
      if (response.ok) {
        const data = await response.json()
        setCountries(data)
      }
    } catch (error) {
      console.error('Error fetching countries:', error)
    }
  }

  // Combined refresh function for upload completion
  const handleUploadComplete = async () => {
    await Promise.all([
      fetchSubmissions(),
      fetchBusinesses()
    ])
  }

  const handleSubmissionAction = async (submissionId: string, action: 'approve' | 'deny') => {
    setActionLoading(submissionId)
    
    try {
      const response = await fetch(`/api/admin/submissions/${submissionId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ action })
      })

      if (response.ok) {
        await fetchSubmissions() // Refresh the list
        await fetchBusinesses() // Refresh businesses in case one was approved
        toast({
          title: 'Success',
          description: `Submission ${action}d successfully`,
        })
      } else {
        const error = await response.json()
        toast({
          title: 'Error',
          description: error.error || 'Action failed',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error(`Error ${action}ing submission:`, error)
      toast({
        title: 'Error',
        description: `Failed to ${action} submission`,
        variant: 'destructive'
      })
    } finally {
      setActionLoading(null)
    }
  }

  const handleDeleteBusiness = async (businessId: string) => {
    setActionLoading(businessId)
    
    try {
      const response = await fetch(`/api/businesses/${businessId}`, {
        method: 'DELETE'
      })

      if (response.ok) {
        await fetchBusinesses() // Refresh the list
        toast({
          title: 'Success',
          description: 'Business deleted successfully',
        })
      } else {
        const error = await response.json()
        toast({
          title: 'Error',
          description: error.error || 'Delete failed',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error deleting business:', error)
      toast({
        title: 'Error',
        description: 'Failed to delete business',
        variant: 'destructive'
      })
    } finally {
      setActionLoading(null)
    }
  }

  const handleEditBusiness = (business: Business) => {
    setEditingBusiness(business)
    setEditFormData({
      name: business.name,
      countryId: business.country.id,
      lightningAccepted: business.lightningAccepted ? 'yes' : 'no',
      website: business.website || '',
      description: business.description || '',
      category: business.category || ''
    })
    setCountrySearch('')
  }

  const handleSaveEdit = async () => {
    if (!editingBusiness) return

    if (!editFormData.name || !editFormData.countryId || !editFormData.lightningAccepted) {
      toast({
        title: 'Missing Information',
        description: 'Please fill in all required fields.',
        variant: 'destructive'
      })
      return
    }

    setEditLoading(true)

    try {
      const response = await fetch(`/api/businesses/${editingBusiness.id}`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          ...editFormData,
          lightningAccepted: editFormData.lightningAccepted === 'yes',
          category: editFormData.category || null
        })
      })

      if (response.ok) {
        await fetchBusinesses() // Refresh the list
        setEditingBusiness(null)
        toast({
          title: 'Success',
          description: 'Business updated successfully',
        })
      } else {
        const error = await response.json()
        toast({
          title: 'Error',
          description: error.error || 'Update failed',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error updating business:', error)
      toast({
        title: 'Error',
        description: 'Failed to update business',
        variant: 'destructive'
      })
    } finally {
      setEditLoading(false)
    }
  }

  const handleCancelEdit = () => {
    setEditingBusiness(null)
    setEditFormData({
      name: '',
      countryId: '',
      lightningAccepted: '',
      website: '',
      description: '',
      category: ''
    })
    setCountrySearch('')
  }

  const handleExportBusinesses = async () => {
    setExportLoading(true)
    
    try {
      const response = await fetch('/api/admin/export-businesses')
      
      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Export failed')
      }

      // Get the filename from response headers or generate default
      const contentDisposition = response.headers.get('Content-Disposition')
      const filename = contentDisposition 
        ? contentDisposition.split('filename="')[1]?.replace('"', '')
        : `lightning-tracker-entries-${new Date().toISOString().split('T')[0]}.csv`

      // Create blob and download
      const blob = await response.blob()
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      window.URL.revokeObjectURL(url)
      document.body.removeChild(a)

      toast({
        title: 'Success',
        description: `Exported ${approvedBusinesses.length} businesses to ${filename}`,
      })
    } catch (error) {
      console.error('Error exporting businesses:', error)
      toast({
        title: 'Export Failed',
        description: error instanceof Error ? error.message : 'Failed to export businesses',
        variant: 'destructive'
      })
    } finally {
      setExportLoading(false)
    }
  }

  // Bulk selection functions
  const toggleSelectAll = (tab: 'pending' | 'approved' | 'denied', items: (Submission | Business)[]) => {
    const itemIds = items.map(item => item.id)
    const setterMap = {
      pending: setSelectedPendingIds,
      approved: setSelectedApprovedIds,
      denied: setSelectedDeniedIds
    }
    
    const currentSelection = tab === 'pending' ? selectedPendingIds : 
                           tab === 'approved' ? selectedApprovedIds : selectedDeniedIds
    
    const isAllSelected = itemIds.every(id => currentSelection.has(id))
    
    if (isAllSelected) {
      // Deselect all
      setterMap[tab](new Set())
    } else {
      // Select all
      setterMap[tab](new Set(itemIds))
    }
  }

  const toggleSelectItem = (tab: 'pending' | 'approved' | 'denied', itemId: string) => {
    const setterMap = {
      pending: setSelectedPendingIds,
      approved: setSelectedApprovedIds,
      denied: setSelectedDeniedIds
    }
    
    const currentSelection = tab === 'pending' ? selectedPendingIds : 
                           tab === 'approved' ? selectedApprovedIds : selectedDeniedIds
    
    const newSelection = new Set(currentSelection)
    if (newSelection.has(itemId)) {
      newSelection.delete(itemId)
    } else {
      newSelection.add(itemId)
    }
    
    setterMap[tab](newSelection)
  }

  // Bulk delete functions
  const handleBulkDeleteSubmissions = async (submissionIds: string[], tab: 'pending' | 'denied') => {
    setBulkDeleteLoading(true)
    
    try {
      const response = await fetch('/api/admin/bulk-delete/submissions', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ submissionIds })
      })

      if (response.ok) {
        const result = await response.json()
        await fetchSubmissions() // Refresh the list
        
        // Clear selection
        if (tab === 'pending') {
          setSelectedPendingIds(new Set())
        } else {
          setSelectedDeniedIds(new Set())
        }
        
        toast({
          title: 'Success',
          description: `${result.deletedCount} submission${result.deletedCount > 1 ? 's' : ''} deleted successfully`,
        })
      } else {
        const error = await response.json()
        toast({
          title: 'Error',
          description: error.error || 'Bulk delete failed',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error bulk deleting submissions:', error)
      toast({
        title: 'Error',
        description: 'Failed to delete submissions',
        variant: 'destructive'
      })
    } finally {
      setBulkDeleteLoading(false)
    }
  }

  const handleBulkDeleteBusinesses = async (businessIds: string[]) => {
    setBulkDeleteLoading(true)
    
    try {
      const response = await fetch('/api/admin/bulk-delete/businesses', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ businessIds })
      })

      if (response.ok) {
        const result = await response.json()
        await fetchBusinesses() // Refresh the list
        
        // Clear selection
        setSelectedApprovedIds(new Set())
        
        toast({
          title: 'Success',
          description: `${result.deletedCount} business${result.deletedCount > 1 ? 'es' : ''} deleted successfully`,
        })
      } else {
        const error = await response.json()
        toast({
          title: 'Error',
          description: error.error || 'Bulk delete failed',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error bulk deleting businesses:', error)
      toast({
        title: 'Error',
        description: 'Failed to delete businesses',
        variant: 'destructive'
      })
    } finally {
      setBulkDeleteLoading(false)
    }
  }

  // Filter functions for search
  const filterItems = (items: (Submission | Business)[], searchTerm: string) => {
    if (!searchTerm.trim()) return items
    
    const term = searchTerm.toLowerCase()
    return items.filter(item => 
      item.name.toLowerCase().includes(term) ||
      item.country.name.toLowerCase().includes(term) ||
      (item.website && item.website.toLowerCase().includes(term)) ||
      (item.description && item.description.toLowerCase().includes(term)) ||
      (item.category && item.category.toLowerCase().includes(term))
    )
  }

  // Apply status and search filters
  const pendingSubmissions = filterItems(
    submissions.filter(s => s.status === 'pending'), 
    pendingSearchTerm
  ) as Submission[]
  
  const approvedBusinesses = filterItems(
    businesses.filter(b => b.status === 'approved'), 
    approvedSearchTerm
  ) as Business[]
  
  const deniedSubmissions = filterItems(
    submissions.filter(s => s.status === 'denied'), 
    deniedSearchTerm
  ) as Submission[]

  if (loading) {
    return (
      <div className="flex justify-center items-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-[#0078FF]" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Data Management Section */}
      <div className="flex flex-col lg:flex-row gap-4">
        <div className="flex-1">
          <SpreadsheetUpload onUploadComplete={handleUploadComplete} />
        </div>
        <div className="flex items-end">
          <Button
            onClick={handleExportBusinesses}
            disabled={exportLoading || approvedBusinesses.length === 0}
            className="w-full lg:w-auto min-w-[200px]"
            variant="outline"
          >
            {exportLoading ? (
              <Loader2 className="h-4 w-4 animate-spin mr-2" />
            ) : (
              <Download className="h-4 w-4 mr-2" />
            )}
            {exportLoading ? 'Exporting...' : `Export All Entries (${approvedBusinesses.length})`}
          </Button>
        </div>
      </div>
      
      {/* Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Pending Review</CardTitle>
            <Clock className="h-4 w-4 text-[#0078FF]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{pendingSubmissions.length}</div>
          </CardContent>
        </Card>
        
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Approved</CardTitle>
            <CheckCircle className="h-4 w-4 text-green-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{approvedBusinesses.length}</div>
          </CardContent>
        </Card>
        
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Denied</CardTitle>
            <XCircle className="h-4 w-4 text-red-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{deniedSubmissions.length}</div>
          </CardContent>
        </Card>
      </div>

      {/* Submissions Tabs */}
      <Tabs defaultValue="pending" className="space-y-4">
        <TabsList>
          <TabsTrigger value="pending">
            Pending ({pendingSubmissions.length})
          </TabsTrigger>
          <TabsTrigger value="approved">
            Approved ({approvedBusinesses.length})
          </TabsTrigger>
          <TabsTrigger value="denied">
            Denied ({deniedSubmissions.length})
          </TabsTrigger>
          <TabsTrigger value="settings">
            <Settings className="h-4 w-4 mr-2" />
            Settings
          </TabsTrigger>
        </TabsList>

        <TabsContent value="pending" className="space-y-4">
          <div className="space-y-4">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 h-4 w-4" />
              <Input
                placeholder="Search pending submissions by name, country, category, website, or description..."
                value={pendingSearchTerm}
                onChange={(e) => setPendingSearchTerm(e.target.value)}
                className="pl-10"
              />
            </div>
            
            {pendingSubmissions.length > 0 && (
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg border">
                <div className="flex items-center gap-3">
                  <Checkbox
                    checked={pendingSubmissions.length > 0 && pendingSubmissions.every(s => selectedPendingIds.has(s.id))}
                    onCheckedChange={() => toggleSelectAll('pending', pendingSubmissions)}
                    disabled={bulkDeleteLoading}
                  />
                  <span className="text-sm font-medium">
                    Select All ({selectedPendingIds.size} of {pendingSubmissions.length} selected)
                  </span>
                </div>
                
                {selectedPendingIds.size > 0 && (
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button
                        variant="destructive"
                        size="sm"
                        disabled={bulkDeleteLoading}
                      >
                        {bulkDeleteLoading ? (
                          <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        ) : (
                          <Trash className="h-4 w-4 mr-2" />
                        )}
                        Delete Selected ({selectedPendingIds.size})
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Delete Pending Submissions</AlertDialogTitle>
                        <AlertDialogDescription>
                          Are you sure you want to delete {selectedPendingIds.size} pending submission{selectedPendingIds.size > 1 ? 's' : ''}? 
                          This action cannot be undone and will permanently remove the submissions from the system.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancel</AlertDialogCancel>
                        <AlertDialogAction
                          onClick={() => handleBulkDeleteSubmissions(Array.from(selectedPendingIds), 'pending')}
                          className="bg-red-600 hover:bg-red-700"
                        >
                          Delete {selectedPendingIds.size} Submission{selectedPendingIds.size > 1 ? 's' : ''}
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                )}
              </div>
            )}
          </div>
          
          {pendingSubmissions.length === 0 ? (
            <Card>
              <CardContent className="pt-6">
                <div className="text-center text-gray-500">
                  {pendingSearchTerm.trim() ? 'No pending submissions match your search.' : 'No pending submissions to review.'}
                </div>
              </CardContent>
            </Card>
          ) : (
            pendingSubmissions.map((submission) => (
              <SubmissionCard
                key={submission.id}
                submission={submission}
                onAction={handleSubmissionAction}
                actionLoading={actionLoading}
                showActions={true}
                isSelected={selectedPendingIds.has(submission.id)}
                onToggleSelect={() => toggleSelectItem('pending', submission.id)}
                bulkDeleteLoading={bulkDeleteLoading}
              />
            ))
          )}
        </TabsContent>

        <TabsContent value="approved" className="space-y-4">
          <div className="space-y-4">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 h-4 w-4" />
              <Input
                placeholder="Search approved businesses by name, country, category, website, or description..."
                value={approvedSearchTerm}
                onChange={(e) => setApprovedSearchTerm(e.target.value)}
                className="pl-10"
              />
            </div>
            
            {approvedBusinesses.length > 0 && (
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg border">
                <div className="flex items-center gap-3">
                  <Checkbox
                    checked={approvedBusinesses.length > 0 && approvedBusinesses.every(b => selectedApprovedIds.has(b.id))}
                    onCheckedChange={() => toggleSelectAll('approved', approvedBusinesses)}
                    disabled={bulkDeleteLoading}
                  />
                  <span className="text-sm font-medium">
                    Select All ({selectedApprovedIds.size} of {approvedBusinesses.length} selected)
                  </span>
                </div>
                
                {selectedApprovedIds.size > 0 && (
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button
                        variant="destructive"
                        size="sm"
                        disabled={bulkDeleteLoading}
                      >
                        {bulkDeleteLoading ? (
                          <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        ) : (
                          <Trash className="h-4 w-4 mr-2" />
                        )}
                        Delete Selected ({selectedApprovedIds.size})
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Delete Approved Businesses</AlertDialogTitle>
                        <AlertDialogDescription>
                          Are you sure you want to delete {selectedApprovedIds.size} approved business{selectedApprovedIds.size > 1 ? 'es' : ''}? 
                          This action cannot be undone and will permanently remove the businesses from the directory.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancel</AlertDialogCancel>
                        <AlertDialogAction
                          onClick={() => handleBulkDeleteBusinesses(Array.from(selectedApprovedIds))}
                          className="bg-red-600 hover:bg-red-700"
                        >
                          Delete {selectedApprovedIds.size} Business{selectedApprovedIds.size > 1 ? 'es' : ''}
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                )}
              </div>
            )}
          </div>
          
          {approvedBusinesses.length === 0 ? (
            <Card>
              <CardContent className="pt-6">
                <div className="text-center text-gray-500">
                  {approvedSearchTerm.trim() ? 'No approved businesses match your search.' : 'No approved businesses yet.'}
                </div>
              </CardContent>
            </Card>
          ) : (
            approvedBusinesses.map((business) => (
              <BusinessCard
                key={business.id}
                business={business}
                onDelete={handleDeleteBusiness}
                onEdit={handleEditBusiness}
                actionLoading={actionLoading}
                isSelected={selectedApprovedIds.has(business.id)}
                onToggleSelect={() => toggleSelectItem('approved', business.id)}
                bulkDeleteLoading={bulkDeleteLoading}
              />
            ))
          )}
        </TabsContent>

        <TabsContent value="denied" className="space-y-4">
          <div className="space-y-4">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 h-4 w-4" />
              <Input
                placeholder="Search denied submissions by name, country, category, website, or description..."
                value={deniedSearchTerm}
                onChange={(e) => setDeniedSearchTerm(e.target.value)}
                className="pl-10"
              />
            </div>
            
            {deniedSubmissions.length > 0 && (
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg border">
                <div className="flex items-center gap-3">
                  <Checkbox
                    checked={deniedSubmissions.length > 0 && deniedSubmissions.every(s => selectedDeniedIds.has(s.id))}
                    onCheckedChange={() => toggleSelectAll('denied', deniedSubmissions)}
                    disabled={bulkDeleteLoading}
                  />
                  <span className="text-sm font-medium">
                    Select All ({selectedDeniedIds.size} of {deniedSubmissions.length} selected)
                  </span>
                </div>
                
                {selectedDeniedIds.size > 0 && (
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button
                        variant="destructive"
                        size="sm"
                        disabled={bulkDeleteLoading}
                      >
                        {bulkDeleteLoading ? (
                          <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        ) : (
                          <Trash className="h-4 w-4 mr-2" />
                        )}
                        Delete Selected ({selectedDeniedIds.size})
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Delete Denied Submissions</AlertDialogTitle>
                        <AlertDialogDescription>
                          Are you sure you want to delete {selectedDeniedIds.size} denied submission{selectedDeniedIds.size > 1 ? 's' : ''}? 
                          This action cannot be undone and will permanently remove the submissions from the system.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancel</AlertDialogCancel>
                        <AlertDialogAction
                          onClick={() => handleBulkDeleteSubmissions(Array.from(selectedDeniedIds), 'denied')}
                          className="bg-red-600 hover:bg-red-700"
                        >
                          Delete {selectedDeniedIds.size} Submission{selectedDeniedIds.size > 1 ? 's' : ''}
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                )}
              </div>
            )}
          </div>
          
          {deniedSubmissions.length === 0 ? (
            <Card>
              <CardContent className="pt-6">
                <div className="text-center text-gray-500">
                  {deniedSearchTerm.trim() ? 'No denied submissions match your search.' : 'No denied submissions.'}
                </div>
              </CardContent>
            </Card>
          ) : (
            deniedSubmissions.map((submission) => (
              <SubmissionCard
                key={submission.id}
                submission={submission}
                onAction={handleSubmissionAction}
                actionLoading={actionLoading}
                showActions={false}
                isSelected={selectedDeniedIds.has(submission.id)}
                onToggleSelect={() => toggleSelectItem('denied', submission.id)}
                bulkDeleteLoading={bulkDeleteLoading}
              />
            ))
          )}
        </TabsContent>

        <TabsContent value="settings" className="space-y-4">
          <AdminSettings onPasswordChanged={handlePasswordChanged} />
        </TabsContent>
      </Tabs>

      {/* Edit Business Modal */}
      <Dialog open={!!editingBusiness} onOpenChange={(open) => !open && handleCancelEdit()}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Edit Business</DialogTitle>
            <DialogDescription>
              Update the business information below.
            </DialogDescription>
          </DialogHeader>
          
          {editingBusiness && (
            <div className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="edit-name">Business Name *</Label>
                <Input
                  id="edit-name"
                  value={editFormData.name}
                  onChange={(e) => setEditFormData(prev => ({ ...prev, name: e.target.value }))}
                  placeholder="Enter business name"
                  className="w-full"
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="edit-country">Country *</Label>
                <div className="space-y-2">
                  <Input
                    placeholder="Search countries..."
                    value={countrySearch}
                    onChange={(e) => setCountrySearch(e.target.value)}
                    className="w-full"
                  />
                  <Select
                    value={editFormData.countryId}
                    onValueChange={(value) => setEditFormData(prev => ({ ...prev, countryId: value }))}
                  >
                    <SelectTrigger className="w-full">
                      <SelectValue placeholder="Select a country" />
                    </SelectTrigger>
                    <SelectContent className="max-h-60">
                      {countries
                        .filter(country => 
                          country.name.toLowerCase().includes(countrySearch.toLowerCase())
                        )
                        .map((country) => (
                          <SelectItem key={country.id} value={country.id}>
                            <div className="flex items-center gap-2">
                              <div className="w-4 h-4 flex-shrink-0">
                                <Image
                                  src={country.flagUrl}
                                  alt={`${country.name} flag`}
                                  width={16}
                                  height={12}
                                  className="rounded-sm object-cover"
                                />
                              </div>
                              {country.name}
                            </div>
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="space-y-2">
                <Label>Lightning Acceptance *</Label>
                <RadioGroup
                  value={editFormData.lightningAccepted}
                  onValueChange={(value) => setEditFormData(prev => ({ ...prev, lightningAccepted: value }))}
                  className="flex gap-6"
                >
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="yes" id="edit-lightning-yes" />
                    <Label htmlFor="edit-lightning-yes" className="cursor-pointer">
                      Yes, accepts Lightning payments
                    </Label>
                  </div>
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="no" id="edit-lightning-no" />
                    <Label htmlFor="edit-lightning-no" className="cursor-pointer">
                      No, does not accept Lightning
                    </Label>
                  </div>
                </RadioGroup>
              </div>

              <div className="space-y-2">
                <Label htmlFor="edit-website">Website (optional)</Label>
                <Input
                  id="edit-website"
                  type="url"
                  value={editFormData.website}
                  onChange={(e) => setEditFormData(prev => ({ ...prev, website: e.target.value }))}
                  placeholder="https://example.com"
                  className="w-full"
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="edit-category">Business Category (optional)</Label>
                <Select
                  value={editFormData.category}
                  onValueChange={(value) => setEditFormData(prev => ({ ...prev, category: value }))}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Select a category" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="">No category</SelectItem>
                    {BUSINESS_CATEGORIES.map((category) => (
                      <SelectItem key={category} value={category}>
                        {category}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label htmlFor="edit-description">Description (optional)</Label>
                <div className="space-y-1">
                  <Textarea
                    id="edit-description"
                    value={editFormData.description}
                    onChange={(e) => setEditFormData(prev => ({ ...prev, description: e.target.value }))}
                    placeholder="Brief description of the business..."
                    className="w-full min-h-[100px] resize-none"
                    maxLength={300}
                  />
                  <div className="flex justify-between text-xs text-gray-500">
                    <span>Keep it brief and descriptive</span>
                    <span className={editFormData.description.length > 250 ? 'text-orange-500 font-medium' : ''}>
                      {editFormData.description.length}/300
                    </span>
                  </div>
                </div>
              </div>
            </div>
          )}
          
          <DialogFooter>
            <Button
              variant="outline"
              onClick={handleCancelEdit}
              disabled={editLoading}
            >
              <X className="h-4 w-4 mr-2" />
              Cancel
            </Button>
            <Button
              onClick={handleSaveEdit}
              disabled={editLoading}
              className="bg-[#0078FF] hover:bg-[#0066CC]"
            >
              {editLoading ? (
                <Loader2 className="h-4 w-4 animate-spin mr-2" />
              ) : (
                <Save className="h-4 w-4 mr-2" />
              )}
              {editLoading ? 'Saving...' : 'Save Changes'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

interface SubmissionCardProps {
  submission: Submission
  onAction: (id: string, action: 'approve' | 'deny') => void
  actionLoading: string | null
  showActions: boolean
  isSelected: boolean
  onToggleSelect: () => void
  bulkDeleteLoading: boolean
}

interface BusinessCardProps {
  business: Business
  onDelete: (id: string) => void
  onEdit: (business: Business) => void
  actionLoading: string | null
  isSelected: boolean
  onToggleSelect: () => void
  bulkDeleteLoading: boolean
}

function BusinessCard({ business, onDelete, onEdit, actionLoading, isSelected, onToggleSelect, bulkDeleteLoading }: BusinessCardProps) {
  return (
    <Card className={`transition-all ${isSelected ? 'ring-2 ring-[#0078FF] bg-blue-50' : ''}`}>
      <CardHeader>
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <Checkbox
              checked={isSelected}
              onCheckedChange={onToggleSelect}
              disabled={bulkDeleteLoading || actionLoading === business.id}
            />
            <CountryFlag country={business.country} />
            <div>
              <CardTitle className="text-xl">{business.name}</CardTitle>
              <CardDescription>{business.country.name}</CardDescription>
            </div>
          </div>
          
          <div className="flex items-center gap-2">
            <Badge
              variant={business.lightningAccepted ? "default" : "secondary"}
              className={business.lightningAccepted 
                ? "bg-green-500 hover:bg-green-600 text-white" 
                : "bg-gray-100 text-gray-600"
              }
            >
              {business.lightningAccepted ? (
                <>
                  <Zap className="h-3 w-3 mr-1" />
                  Accepts Lightning
                </>
              ) : (
                <>
                  <ZapOff className="h-3 w-3 mr-1" />
                  No Lightning
                </>
              )}
            </Badge>
            
            <Badge variant="default">
              {business.status}
            </Badge>
          </div>
        </div>
      </CardHeader>
      
      <CardContent className="space-y-4">
        {business.category && (
          <div className="mb-3">
            <Badge variant="outline" className="bg-[#0078FF] text-white border-[#0078FF] hover:bg-[#0066CC]">
              {business.category}
            </Badge>
          </div>
        )}
        
        {business.description && (
          <p className="text-gray-600">{business.description}</p>
        )}
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          {business.website && (
            <div>
              <span className="font-medium">Website: </span>
              <a 
                href={business.website} 
                target="_blank" 
                rel="noopener noreferrer"
                className="text-blue-600 hover:underline inline-flex items-center gap-1"
              >
                {business.website}
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          )}
          
          <div>
            <span className="font-medium">Added: </span>
            <span className="text-gray-600">
              {new Date(business.createdAt).toLocaleDateString()}
            </span>
          </div>
        </div>
        
        <div className="flex justify-end gap-2 pt-4 border-t">
          <Button
            variant="outline"
            disabled={actionLoading === business.id}
            size="sm"
            onClick={() => onEdit(business)}
            className="border-[#0078FF] text-[#0078FF] hover:bg-[#0078FF] hover:text-white"
          >
            <Edit className="h-4 w-4 mr-2" />
            Edit
          </Button>
          
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button
                variant="destructive"
                disabled={actionLoading === business.id}
                size="sm"
              >
                {actionLoading === business.id ? (
                  <Loader2 className="h-4 w-4 animate-spin mr-2" />
                ) : (
                  <Trash2 className="h-4 w-4 mr-2" />
                )}
                Delete Business
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete Business</AlertDialogTitle>
                <AlertDialogDescription>
                  Are you sure you want to delete "{business.name}"? This action cannot be undone and will permanently remove the business from the directory.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={() => onDelete(business.id)}
                  className="bg-red-600 hover:bg-red-700"
                >
                  Delete
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </CardContent>
    </Card>
  )
}

function SubmissionCard({ submission, onAction, actionLoading, showActions, isSelected, onToggleSelect, bulkDeleteLoading }: SubmissionCardProps) {
  return (
    <Card className={`transition-all ${isSelected ? 'ring-2 ring-[#0078FF] bg-blue-50' : ''}`}>
      <CardHeader>
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <Checkbox
              checked={isSelected}
              onCheckedChange={onToggleSelect}
              disabled={bulkDeleteLoading || actionLoading === submission.id}
            />
            <CountryFlag country={submission.country} />
            <div>
              <CardTitle className="text-xl">{submission.name}</CardTitle>
              <CardDescription>{submission.country.name}</CardDescription>
            </div>
          </div>
          
          <div className="flex items-center gap-2">
            <Badge
              variant={submission.lightningAccepted ? "default" : "secondary"}
              className={submission.lightningAccepted 
                ? "bg-green-500 hover:bg-green-600 text-white" 
                : "bg-gray-100 text-gray-600"
              }
            >
              {submission.lightningAccepted ? (
                <>
                  <Zap className="h-3 w-3 mr-1" />
                  Accepts Lightning
                </>
              ) : (
                <>
                  <ZapOff className="h-3 w-3 mr-1" />
                  No Lightning
                </>
              )}
            </Badge>
            
            <Badge 
              variant={
                submission.status === 'pending' ? 'secondary' :
                submission.status === 'approved' ? 'default' : 'destructive'
              }
            >
              {submission.status}
            </Badge>
          </div>
        </div>
      </CardHeader>
      
      <CardContent className="space-y-4">
        {submission.category && (
          <div className="mb-3">
            <Badge variant="outline" className="bg-blue-100 text-blue-700 border-blue-200">
              {submission.category}
            </Badge>
          </div>
        )}
        
        {submission.description && (
          <p className="text-gray-600">{submission.description}</p>
        )}
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          {submission.website && (
            <div>
              <span className="font-medium">Website: </span>
              <a 
                href={submission.website} 
                target="_blank" 
                rel="noopener noreferrer"
                className="text-blue-600 hover:underline inline-flex items-center gap-1"
              >
                {submission.website}
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          )}
          
          {submission.submitterEmail && (
            <div>
              <span className="font-medium">Submitter: </span>
              <span className="text-gray-600">{submission.submitterEmail}</span>
            </div>
          )}
          
          <div>
            <span className="font-medium">Submitted: </span>
            <span className="text-gray-600">
              {new Date(submission.createdAt).toLocaleDateString()}
            </span>
          </div>
        </div>
        
        {showActions && (
          <div className="flex gap-3 pt-4 border-t">
            <Button
              onClick={() => onAction(submission.id, 'approve')}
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
              onClick={() => onAction(submission.id, 'deny')}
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
        )}
      </CardContent>
    </Card>
  )
}
