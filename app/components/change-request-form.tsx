
'use client'

import { useState, useEffect } from 'react'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Loader2 } from 'lucide-react'
import { BUSINESS_CATEGORIES } from '@/lib/constants'

interface Country {
  id: string
  name: string
  code: string
  flagUrl: string
}

interface Business {
  id: string
  name: string
  lightningAccepted: boolean
  website?: string
  description?: string
  category?: string
  country: {
    id: string
    name: string
    code: string
    flagUrl: string
  }
}

interface ChangeRequestFormProps {
  business: Business
  isOpen: boolean
  onClose: () => void
  onSuccess?: () => void
}

export function ChangeRequestForm({ business, isOpen, onClose, onSuccess }: ChangeRequestFormProps) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [countries, setCountries] = useState<Country[]>([])
  const [loadingCountries, setLoadingCountries] = useState(false)
  
  // Form fields
  const [reason, setReason] = useState('')
  const [newName, setNewName] = useState(business?.name || '')
  const [newCategory, setNewCategory] = useState(business?.category || '')
  const [newCountryId, setNewCountryId] = useState(business?.country?.id || '')
  const [newWebsite, setNewWebsite] = useState(business?.website || '')
  const [newDescription, setNewDescription] = useState(business?.description || '')

  // Load countries when component mounts
  useEffect(() => {
    const fetchCountries = async () => {
      if (countries.length === 0) {
        setLoadingCountries(true)
        try {
          const response = await fetch('/api/countries/all')
          if (response.ok) {
            const data = await response.json()
            setCountries(data || [])
          }
        } catch (error) {
          console.error('Error fetching countries:', error)
        } finally {
          setLoadingCountries(false)
        }
      }
    }
    
    if (isOpen) {
      fetchCountries()
    }
  }, [isOpen, countries.length])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    
    if (!reason.trim()) {
      alert('Please provide a reason for this change request.')
      return
    }

    setIsSubmitting(true)

    try {
      const response = await fetch('/api/change-requests', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          businessId: business.id,
          reason: reason,
          proposedName: newName,
          proposedCountryId: newCountryId,
          proposedLightningAccepted: business.lightningAccepted, // Keep original lightning status
          proposedWebsite: newWebsite,
          proposedDescription: newDescription,
          proposedCategory: newCategory
        })
      })

      if (response.ok) {
        alert('Change request submitted successfully! It will be reviewed by an administrator.')
        onSuccess?.()
        onClose()
        setReason('')
        setNewName(business.name)
        setNewCategory(business.category || '')
        setNewCountryId(business.country.id)
        setNewWebsite(business.website || '')
        setNewDescription(business.description || '')
      } else {
        const errorData = await response.json()
        throw new Error(errorData.error || 'Failed to submit change request')
      }
    } catch (error: any) {
      console.error('Error submitting change request:', error)
      alert('Failed to submit change request. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  // Reset form when dialog opens (only when not already initialized)
  useEffect(() => {
    if (isOpen && newName !== business?.name) {
      setNewName(business?.name || '')
      setNewCategory(business?.category || '')
      setNewCountryId(business?.country?.id || '')
      setNewWebsite(business?.website || '')
      setNewDescription(business?.description || '')
      setReason('')
    }
  }, [isOpen, business?.name, business?.category, business?.country?.id, business?.website, business?.description])

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Request Changes</DialogTitle>
          <DialogDescription>
            Request changes to {business?.name}. Update any of the fields below. Changes will be reviewed by an administrator.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Business Name */}
            <div className="space-y-2">
              <Label htmlFor="newName">Business Name</Label>
              <Input
                id="newName"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Business name"
              />
            </div>

            {/* Category */}
            <div className="space-y-2">
              <Label htmlFor="newCategory">Category</Label>
              <Select value={newCategory} onValueChange={setNewCategory}>
                <SelectTrigger>
                  <SelectValue placeholder="Select category" />
                </SelectTrigger>
                <SelectContent>
                  {BUSINESS_CATEGORIES.map((category) => (
                    <SelectItem key={category} value={category}>
                      {category}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* Country */}
            <div className="space-y-2">
              <Label htmlFor="newCountry">Country</Label>
              <Select value={newCountryId} onValueChange={setNewCountryId} disabled={loadingCountries}>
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

            {/* Website */}
            <div className="space-y-2">
              <Label htmlFor="newWebsite">Website (optional)</Label>
              <Input
                id="newWebsite"
                value={newWebsite}
                onChange={(e) => setNewWebsite(e.target.value)}
                placeholder="https://example.com"
                type="url"
              />
            </div>
          </div>

          {/* Description */}
          <div className="space-y-2">
            <Label htmlFor="newDescription">Description (optional)</Label>
            <Textarea
              id="newDescription"
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              placeholder="Brief description of the business..."
              rows={3}
            />
          </div>

          {/* Reason */}
          <div className="space-y-2">
            <Label htmlFor="reason">Reason for Change *</Label>
            <Textarea
              id="reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Please explain why you're requesting these changes..."
              rows={3}
              required
            />
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  Submitting...
                </>
              ) : (
                'Submit Request'
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
