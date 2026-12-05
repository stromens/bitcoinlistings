
'use client'

import { useState, useEffect } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Separator } from '@/components/ui/separator'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from '@/components/ui/alert-dialog'
import { Mail, Lock, Save, Eye, EyeOff, User, Calendar, Palette } from 'lucide-react'
import { useToast } from '@/hooks/use-toast'
import { useSession } from 'next-auth/react'
import { useURLTheme } from '@/hooks/use-url-theme'

interface AdminSettingsProps {
  onPasswordChanged?: () => void
}

export function AdminSettings({ onPasswordChanged }: AdminSettingsProps) {
  const { data: session } = useSession()
  const { toast } = useToast()
  const { theme, resolvedTheme, setTheme } = useURLTheme()
  
  // Email change state
  const [currentEmail, setCurrentEmail] = useState('')
  const [newEmail, setNewEmail] = useState('')
  const [emailLoading, setEmailLoading] = useState(false)
  
  // Password change state
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordLoading, setPasswordLoading] = useState(false)
  const [showCurrentPassword, setShowCurrentPassword] = useState(false)
  const [showNewPassword, setShowNewPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  
  // Settings info state
  const [settingsInfo, setSettingsInfo] = useState<{
    email: string
    lastUpdated: string
    role: string
  } | null>(null)
  const [infoLoading, setInfoLoading] = useState(true)

  useEffect(() => {
    fetchSettingsInfo()
  }, [])

  const fetchSettingsInfo = async () => {
    try {
      const response = await fetch('/api/admin/settings')
      if (response.ok) {
        const data = await response.json()
        setSettingsInfo(data)
        setCurrentEmail(data.email)
        setNewEmail(data.email)
      } else {
        toast({
          title: 'Error',
          description: 'Failed to load settings information',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error fetching settings:', error)
      toast({
        title: 'Error',
        description: 'Failed to load settings information',
        variant: 'destructive'
      })
    } finally {
      setInfoLoading(false)
    }
  }

  const handleEmailChange = async () => {
    if (!newEmail || !newEmail.trim()) {
      toast({
        title: 'Error',
        description: 'Email cannot be empty',
        variant: 'destructive'
      })
      return
    }

    if (!isValidEmail(newEmail)) {
      toast({
        title: 'Error',
        description: 'Please enter a valid email address',
        variant: 'destructive'
      })
      return
    }

    if (newEmail === currentEmail) {
      toast({
        title: 'Info',
        description: 'No changes made to email address',
      })
      return
    }

    setEmailLoading(true)
    
    try {
      const response = await fetch('/api/admin/settings/email', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ newEmail })
      })

      const data = await response.json()

      if (response.ok) {
        setCurrentEmail(newEmail)
        setSettingsInfo(prev => prev ? { ...prev, email: newEmail, lastUpdated: new Date().toISOString() } : null)
        toast({
          title: 'Success',
          description: 'Email address updated successfully',
        })
      } else {
        toast({
          title: 'Error',
          description: data.error || 'Failed to update email',
          variant: 'destructive'
        })
        setNewEmail(currentEmail) // Reset to current email
      }
    } catch (error) {
      console.error('Error updating email:', error)
      toast({
        title: 'Error',
        description: 'Failed to update email address',
        variant: 'destructive'
      })
      setNewEmail(currentEmail) // Reset to current email
    } finally {
      setEmailLoading(false)
    }
  }

  const handlePasswordChange = async () => {
    // Validation
    if (!currentPassword || !newPassword || !confirmPassword) {
      toast({
        title: 'Error',
        description: 'All password fields are required',
        variant: 'destructive'
      })
      return
    }

    if (newPassword !== confirmPassword) {
      toast({
        title: 'Error',
        description: 'New password and confirmation do not match',
        variant: 'destructive'
      })
      return
    }

    if (newPassword.length < 8) {
      toast({
        title: 'Error',
        description: 'New password must be at least 8 characters long',
        variant: 'destructive'
      })
      return
    }

    if (newPassword === currentPassword) {
      toast({
        title: 'Error',
        description: 'New password must be different from current password',
        variant: 'destructive'
      })
      return
    }

    setPasswordLoading(true)
    
    try {
      const response = await fetch('/api/admin/settings/password', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ 
          currentPassword, 
          newPassword 
        })
      })

      const data = await response.json()

      if (response.ok) {
        // Clear password fields
        setCurrentPassword('')
        setNewPassword('')
        setConfirmPassword('')
        
        setSettingsInfo(prev => prev ? { ...prev, lastUpdated: new Date().toISOString() } : null)
        
        toast({
          title: 'Success',
          description: 'Password updated successfully. You will be logged out shortly.',
        })

        // Call the callback to handle logout
        if (onPasswordChanged) {
          setTimeout(() => {
            onPasswordChanged()
          }, 2000)
        }
      } else {
        toast({
          title: 'Error',
          description: data.error || 'Failed to update password',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error updating password:', error)
      toast({
        title: 'Error',
        description: 'Failed to update password',
        variant: 'destructive'
      })
    } finally {
      setPasswordLoading(false)
    }
  }

  const isValidEmail = (email: string) => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
    return emailRegex.test(email)
  }

  const formatDate = (dateString: string) => {
    try {
      return new Date(dateString).toLocaleString()
    } catch {
      return 'Unknown'
    }
  }

  if (infoLoading) {
    return (
      <div className="space-y-6">
        <div className="animate-pulse">
          <div className="h-4 bg-gray-200 rounded w-1/4 mb-4"></div>
          <div className="space-y-4">
            <div className="h-32 bg-gray-200 rounded"></div>
            <div className="h-32 bg-gray-200 rounded"></div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Settings Overview */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <User className="h-5 w-5" />
            Account Information
          </CardTitle>
          <CardDescription>
            Your current account details and last update information
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <Label className="text-sm font-medium text-gray-500">Current Email</Label>
              <p className="text-sm font-medium">{settingsInfo?.email || 'Loading...'}</p>
            </div>
            <div>
              <Label className="text-sm font-medium text-gray-500">Role</Label>
              <p className="text-sm font-medium capitalize">{settingsInfo?.role || 'Loading...'}</p>
            </div>
            <div className="md:col-span-2">
              <Label className="text-sm font-medium text-gray-500">Last Updated</Label>
              <p className="text-sm font-medium flex items-center gap-1">
                <Calendar className="h-4 w-4" />
                {settingsInfo?.lastUpdated ? formatDate(settingsInfo.lastUpdated) : 'Never'}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Theme Management Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Palette className="h-5 w-5" />
            Theme Management
          </CardTitle>
          <CardDescription>
            Admin-only access to dim mode. Regular users can access it via direct URL only.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label className="text-sm font-medium">Current Theme</Label>
            <p className="text-sm font-medium capitalize">
              {resolvedTheme || theme} {theme === 'system' && resolvedTheme && `(${resolvedTheme})`}
            </p>
          </div>
          
          <div className="space-y-3">
            <Label className="text-sm font-medium">Switch Theme</Label>
            <div className="flex flex-wrap gap-2">
              <Button
                variant={resolvedTheme === 'light' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setTheme('light')}
                className="flex items-center gap-2"
              >
                ☀️ Light Mode
              </Button>
              <Button
                variant={resolvedTheme === 'dark' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setTheme('dark')}
                className="flex items-center gap-2"
              >
                🌙 Dark Mode
              </Button>
              <Button
                variant={resolvedTheme === 'dim' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setTheme('dim')}
                className="flex items-center gap-2 bg-[#00254E] hover:bg-[#00346F] text-white border-[#00254E] hover:border-[#00346F]"
              >
                🌌 Dim Mode
              </Button>
              <Button
                variant={theme === 'system' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setTheme('system')}
                className="flex items-center gap-2"
              >
                💻 System
              </Button>
            </div>
          </div>

          <div className="p-3 bg-blue-50 dark:bg-blue-950 dim:bg-blue-900/50 rounded-lg text-sm">
            <p className="font-medium text-blue-900 dark:text-blue-100 dim:text-blue-100 mb-1">
              Shareable Links:
            </p>
            <div className="space-y-1 text-blue-800 dark:text-blue-200 dim:text-blue-200">
              <p>• Light: <code className="bg-blue-100 dark:bg-blue-800 dim:bg-blue-800 px-1 rounded">?theme=light</code></p>
              <p>• Dark: <code className="bg-blue-100 dark:bg-blue-800 dim:bg-blue-800 px-1 rounded">?theme=dark</code></p>
              <p>• Dim: <code className="bg-blue-100 dark:bg-blue-800 dim:bg-blue-800 px-1 rounded">?theme=dim</code></p>
            </div>
          </div>
        </CardContent>
      </Card>

      <Separator />

      {/* Email Change Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Mail className="h-5 w-5" />
            Change Email Address
          </CardTitle>
          <CardDescription>
            Update your login email address. Make sure you have access to the new email.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="currentEmail">Current Email</Label>
            <Input
              id="currentEmail"
              type="email"
              value={currentEmail}
              disabled
              className="bg-gray-50"
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="newEmail">New Email Address</Label>
            <Input
              id="newEmail"
              type="email"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              placeholder="Enter new email address"
              disabled={emailLoading}
            />
          </div>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button 
                className="w-full md:w-auto"
                disabled={emailLoading || newEmail === currentEmail || !isValidEmail(newEmail)}
              >
                {emailLoading ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                    Updating...
                  </>
                ) : (
                  <>
                    <Save className="h-4 w-4 mr-2" />
                    Update Email
                  </>
                )}
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Confirm Email Change</AlertDialogTitle>
                <AlertDialogDescription>
                  Are you sure you want to change your email from <strong>{currentEmail}</strong> to <strong>{newEmail}</strong>? 
                  Make sure you have access to the new email address.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction onClick={handleEmailChange}>
                  Update Email
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </CardContent>
      </Card>

      <Separator />

      {/* Password Change Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Lock className="h-5 w-5" />
            Change Password
          </CardTitle>
          <CardDescription>
            Update your account password. You will be logged out after changing your password.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="currentPassword">Current Password</Label>
            <div className="relative">
              <Input
                id="currentPassword"
                type={showCurrentPassword ? "text" : "password"}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter current password"
                disabled={passwordLoading}
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent"
                onClick={() => setShowCurrentPassword(!showCurrentPassword)}
              >
                {showCurrentPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </Button>
            </div>
          </div>
          
          <div className="space-y-2">
            <Label htmlFor="newPassword">New Password</Label>
            <div className="relative">
              <Input
                id="newPassword"
                type={showNewPassword ? "text" : "password"}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter new password (min. 8 characters)"
                disabled={passwordLoading}
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent"
                onClick={() => setShowNewPassword(!showNewPassword)}
              >
                {showNewPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </Button>
            </div>
          </div>
          
          <div className="space-y-2">
            <Label htmlFor="confirmPassword">Confirm New Password</Label>
            <div className="relative">
              <Input
                id="confirmPassword"
                type={showConfirmPassword ? "text" : "password"}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Confirm new password"
                disabled={passwordLoading}
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent"
                onClick={() => setShowConfirmPassword(!showConfirmPassword)}
              >
                {showConfirmPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </Button>
            </div>
          </div>

          {/* Password requirements */}
          <div className="text-sm text-gray-600 bg-gray-50 p-3 rounded-md">
            <p className="font-medium mb-1">Password Requirements:</p>
            <ul className="list-disc list-inside space-y-1">
              <li>At least 8 characters long</li>
              <li>Different from current password</li>
              <li>Must match confirmation password</li>
            </ul>
          </div>
          
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button 
                variant="destructive"
                className="w-full md:w-auto"
                disabled={
                  passwordLoading || 
                  !currentPassword || 
                  !newPassword || 
                  !confirmPassword ||
                  newPassword !== confirmPassword ||
                  newPassword.length < 8
                }
              >
                {passwordLoading ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                    Updating...
                  </>
                ) : (
                  <>
                    <Lock className="h-4 w-4 mr-2" />
                    Change Password
                  </>
                )}
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Confirm Password Change</AlertDialogTitle>
                <AlertDialogDescription>
                  Are you sure you want to change your password? You will be logged out automatically after the password is updated and will need to sign in again with your new password.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction onClick={handlePasswordChange} className="bg-red-600 hover:bg-red-700">
                  Change Password
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </CardContent>
      </Card>
    </div>
  )
}
