

'use client'

import { useState } from 'react'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { Loader2, AlertTriangle } from 'lucide-react'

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

interface DeletionRequestFormProps {
  business: Business
  isOpen: boolean
  onClose: () => void
  onSuccess?: () => void
}

export function DeletionRequestForm({ business, isOpen, onClose, onSuccess }: DeletionRequestFormProps) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [reason, setReason] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    
    if (!reason.trim()) {
      alert('Please provide a reason for requesting deletion of this business.')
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
          reason: reason.trim(),
          requestType: 'deletion'
        })
      })

      if (response.ok) {
        alert('Deletion request submitted successfully! It will be reviewed by a moderator.')
        onSuccess?.()
        onClose()
        setReason('')
      } else {
        const errorData = await response.json()
        throw new Error(errorData.error || 'Failed to submit deletion request')
      }
    } catch (error: any) {
      console.error('Error submitting deletion request:', error)
      alert('Failed to submit deletion request. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  // Reset form when dialog opens
  const handleOpenChange = (open: boolean) => {
    if (!open) {
      setReason('')
      onClose()
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-red-600">
            <AlertTriangle className="h-5 w-5" />
            Request Deletion
          </DialogTitle>
          <DialogDescription>
            Request deletion of <strong>{business?.name}</strong>. 
            Please provide a reason why this business should be removed from the directory.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="reason">
              Reason for deletion <span className="text-red-500">*</span>
            </Label>
            <Textarea
              id="reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g., Business is permanently closed, No longer accepts Bitcoin, Duplicate listing, etc."
              rows={4}
              maxLength={500}
              required
            />
            <p className="text-xs text-gray-500">
              {reason.length}/500 characters
            </p>
          </div>

          <DialogFooter className="flex gap-2">
            <Button 
              type="button" 
              variant="outline" 
              onClick={onClose}
              disabled={isSubmitting}
            >
              Cancel
            </Button>
            <Button 
              type="submit" 
              variant="destructive"
              disabled={isSubmitting || !reason.trim()}
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin mr-2" />
                  Submitting...
                </>
              ) : (
                'Request Deletion'
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

