
'use client'

import { useState, useEffect } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Clock, CheckCircle, Loader2, XCircle, Zap, ZapOff, ExternalLink } from 'lucide-react'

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
}

interface Business {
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
}

interface ChangeRequest {
  id: string
  businessId: string
  reason: string
  status: string
  requestType: string
  createdAt: string
  // Original data
  originalName: string
  originalCountryId: string
  originalLightningAccepted: boolean
  originalWebsite?: string
  originalDescription?: string
  originalCategory?: string
  // Proposed changes
  proposedName?: string
  proposedCountryId?: string
  proposedLightningAccepted?: boolean
  proposedWebsite?: string
  proposedDescription?: string
  proposedCategory?: string
  // Relations
  business: {
    id: string
    name: string
    country: {
      name: string
    }
  }
  originalCountry: {
    name: string
  }
  proposedCountry?: {
    name: string
  }
}

export function AdminDashboard() {
  const [submissions, setSubmissions] = useState<Submission[]>([])
  const [businesses, setBusinesses] = useState<Business[]>([])
  const [changeRequests, setChangeRequests] = useState<ChangeRequest[]>([])
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState<string | null>(null)

  useEffect(() => {
    loadData()
  }, [])

  const loadData = async () => {
    setLoading(true)
    try {
      await Promise.all([
        fetchSubmissions(),
        fetchBusinesses(),
        fetchChangeRequests()
      ])
    } catch (error) {
      console.error('Error loading data:', error)
    } finally {
      setLoading(false)
    }
  }

  const fetchSubmissions = async () => {
    try {
      const response = await fetch('/api/submissions')
      if (response.ok) {
        const data = await response.json()
        setSubmissions(data || [])
      }
    } catch (error) {
      console.error('Error fetching submissions:', error)
    }
  }

  const fetchBusinesses = async () => {
    try {
      const response = await fetch('/api/admin/businesses')
      if (response.ok) {
        const data = await response.json()
        setBusinesses(data.businesses || [])
      }
    } catch (error) {
      console.error('Error fetching businesses:', error)
    }
  }

  const fetchChangeRequests = async () => {
    try {
      const response = await fetch('/api/change-requests')
      if (response.ok) {
        const data = await response.json()
        setChangeRequests(data || [])
      }
    } catch (error) {
      console.error('Error fetching change requests:', error)
    }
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
        await Promise.all([fetchSubmissions(), fetchBusinesses()])
        console.log(`Submission ${action}d successfully`)
      } else {
        const error = await response.json()
        console.error(error?.error || 'Action failed')
      }
    } catch (error) {
      console.error(`Error ${action}ing submission:`, error)
    } finally {
      setActionLoading(null)
    }
  }

  const handleChangeRequestAction = async (changeRequestId: string, action: 'approve' | 'deny') => {
    setActionLoading(changeRequestId)
    
    try {
      const response = await fetch(`/api/change-requests/${changeRequestId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ action })
      })

      if (response.ok) {
        await Promise.all([fetchChangeRequests(), fetchBusinesses()])
        console.log(`Change request ${action}d successfully`)
      } else {
        const error = await response.json()
        console.error(error?.error || 'Action failed')
      }
    } catch (error) {
      console.error(`Error ${action}ing change request:`, error)
    } finally {
      setActionLoading(null)
    }
  }

  const handleDeleteBusiness = async (businessId: string) => {
    setActionLoading(businessId)
    
    try {
      const response = await fetch(`/api/admin/businesses/${businessId}`, {
        method: 'DELETE'
      })

      if (response.ok) {
        await fetchBusinesses()
        console.log('Business deleted successfully')
      } else {
        const error = await response.json()
        console.error(error?.error || 'Delete failed')
      }
    } catch (error) {
      console.error('Error deleting business:', error)
    } finally {
      setActionLoading(null)
    }
  }

  const pendingSubmissions = submissions.filter(s => s?.status === 'pending')
  const approvedBusinesses = businesses.filter(b => b?.status === 'approved')
  const pendingChangeRequests = changeRequests.filter(cr => cr?.status === 'pending')

  if (loading) {
    return (
      <div className="flex justify-center items-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-[#0078FF]" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">New Submissions</CardTitle>
            <Clock className="h-4 w-4 text-[#0078FF]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{pendingSubmissions.length}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Change Requests</CardTitle>
            <Clock className="h-4 w-4 text-orange-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{pendingChangeRequests.length}</div>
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
      </div>

      {/* Main Content Tabs */}
      <Tabs defaultValue="submissions" className="space-y-4">
        <TabsList>
          <TabsTrigger value="submissions">
            New Submissions ({pendingSubmissions.length})
          </TabsTrigger>
          <TabsTrigger value="changes">
            Change Requests ({pendingChangeRequests.length})
          </TabsTrigger>
          <TabsTrigger value="approved">
            Approved ({approvedBusinesses.length})
          </TabsTrigger>
        </TabsList>

        {/* New Submissions Tab */}
        <TabsContent value="submissions" className="space-y-4">
          {pendingSubmissions.length === 0 ? (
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
                  <div className="flex items-start justify-between">
                    <div>
                      <CardTitle className="text-lg">{submission.name}</CardTitle>
                      <CardDescription>
                        {submission.country?.name} • Submitted on {new Date(submission.createdAt).toLocaleDateString()}
                      </CardDescription>
                    </div>
                    <Badge variant={submission.lightningAccepted ? "default" : "secondary"}>
                      {submission.lightningAccepted ? (
                        <><Zap className="h-3 w-3 mr-1" /> Lightning</>
                      ) : (
                        <><ZapOff className="h-3 w-3 mr-1" /> No Lightning</>
                      )}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {submission.website && (
                    <div>
                      <strong>Website: </strong>
                      <a href={submission.website} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline inline-flex items-center">
                        {submission.website}
                        <ExternalLink className="h-3 w-3 ml-1" />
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

        {/* Change Requests Tab */}
        <TabsContent value="changes" className="space-y-4">
          {pendingChangeRequests.length === 0 ? (
            <Card>
              <CardContent className="pt-6">
                <div className="text-center text-gray-500">
                  No pending change requests.
                </div>
              </CardContent>
            </Card>
          ) : (
            pendingChangeRequests.map((changeRequest) => (
              <Card key={changeRequest.id}>
                <CardHeader>
                  <div className="flex items-start justify-between">
                    <div>
                      <CardTitle className="text-lg">{changeRequest.business.name}</CardTitle>
                      <CardDescription>
                        {changeRequest.requestType === 'deletion' ? 'Deletion Request' : 'Change Request'} • 
                        {changeRequest.originalCountry?.name} • 
                        Submitted on {new Date(changeRequest.createdAt).toLocaleDateString()}
                      </CardDescription>
                    </div>
                    <Badge variant={changeRequest.requestType === 'deletion' ? "destructive" : "secondary"}>
                      {changeRequest.requestType === 'deletion' ? 'Delete' : 'Update'}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div>
                    <strong>Reason: </strong>
                    {changeRequest.reason}
                  </div>

                  {changeRequest.requestType === 'change' && (
                    <div className="space-y-3">
                      <h4 className="font-medium">Proposed Changes:</h4>
                      
                      {changeRequest.proposedName && changeRequest.proposedName !== changeRequest.originalName && (
                        <div className="bg-gray-50 dark:bg-gray-800 p-3 rounded">
                          <strong>Name:</strong><br />
                          <span className="text-red-600">- {changeRequest.originalName}</span><br />
                          <span className="text-green-600">+ {changeRequest.proposedName}</span>
                        </div>
                      )}

                      {changeRequest.proposedCountryId && changeRequest.proposedCountry && (
                        <div className="bg-gray-50 dark:bg-gray-800 p-3 rounded">
                          <strong>Country:</strong><br />
                          <span className="text-red-600">- {changeRequest.originalCountry.name}</span><br />
                          <span className="text-green-600">+ {changeRequest.proposedCountry.name}</span>
                        </div>
                      )}

                      {changeRequest.proposedWebsite !== null && changeRequest.proposedWebsite !== changeRequest.originalWebsite && (
                        <div className="bg-gray-50 dark:bg-gray-800 p-3 rounded">
                          <strong>Website:</strong><br />
                          <span className="text-red-600">- {changeRequest.originalWebsite || 'None'}</span><br />
                          <span className="text-green-600">+ {changeRequest.proposedWebsite || 'None'}</span>
                        </div>
                      )}

                      {changeRequest.proposedDescription !== null && changeRequest.proposedDescription !== changeRequest.originalDescription && (
                        <div className="bg-gray-50 dark:bg-gray-800 p-3 rounded">
                          <strong>Description:</strong><br />
                          <span className="text-red-600">- {changeRequest.originalDescription || 'None'}</span><br />
                          <span className="text-green-600">+ {changeRequest.proposedDescription || 'None'}</span>
                        </div>
                      )}

                      {changeRequest.proposedCategory && changeRequest.proposedCategory !== changeRequest.originalCategory && (
                        <div className="bg-gray-50 dark:bg-gray-800 p-3 rounded">
                          <strong>Category:</strong><br />
                          <span className="text-red-600">- {changeRequest.originalCategory || 'None'}</span><br />
                          <span className="text-green-600">+ {changeRequest.proposedCategory}</span>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="flex gap-2 pt-4">
                    <Button
                      onClick={() => handleChangeRequestAction(changeRequest.id, 'approve')}
                      disabled={actionLoading === changeRequest.id}
                      className="flex-1"
                    >
                      {actionLoading === changeRequest.id ? (
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                      ) : (
                        <CheckCircle className="h-4 w-4 mr-2" />
                      )}
                      Approve
                    </Button>
                    
                    <Button
                      variant="destructive"
                      onClick={() => handleChangeRequestAction(changeRequest.id, 'deny')}
                      disabled={actionLoading === changeRequest.id}
                      className="flex-1"
                    >
                      {actionLoading === changeRequest.id ? (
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

        {/* Approved Businesses Tab */}
        <TabsContent value="approved" className="space-y-4">
          {approvedBusinesses.length === 0 ? (
            <Card>
              <CardContent className="pt-6">
                <div className="text-center text-gray-500">
                  No approved businesses yet.
                </div>
              </CardContent>
            </Card>
          ) : (
            approvedBusinesses.map((business) => (
              <Card key={business.id}>
                <CardHeader>
                  <div className="flex items-start justify-between">
                    <div>
                      <CardTitle className="text-lg">{business.name}</CardTitle>
                      <CardDescription>
                        {business.country?.name} • Added on {new Date(business.createdAt).toLocaleDateString()}
                      </CardDescription>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={business.lightningAccepted ? "default" : "secondary"}>
                        {business.lightningAccepted ? (
                          <><Zap className="h-3 w-3 mr-1" /> Lightning</>
                        ) : (
                          <><ZapOff className="h-3 w-3 mr-1" /> No Lightning</>
                        )}
                      </Badge>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {business.website && (
                    <div>
                      <strong>Website: </strong>
                      <a href={business.website} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline inline-flex items-center">
                        {business.website}
                        <ExternalLink className="h-3 w-3 ml-1" />
                      </a>
                    </div>
                  )}
                  
                  {business.description && (
                    <div>
                      <strong>Description: </strong>
                      {business.description}
                    </div>
                  )}

                  <div className="flex justify-end pt-4">
                    <Button
                      variant="destructive"
                      size="sm"
                      onClick={() => handleDeleteBusiness(business.id)}
                      disabled={actionLoading === business.id}
                    >
                      {actionLoading === business.id ? (
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                      ) : (
                        <XCircle className="h-4 w-4 mr-2" />
                      )}
                      Delete
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}
