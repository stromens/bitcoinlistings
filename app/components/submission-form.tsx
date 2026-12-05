
'use client'

import { useState, useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Loader2, Send, CheckCircle, Search } from 'lucide-react'
import { useToast } from '@/hooks/use-toast'
import Image from 'next/image'
import { BUSINESS_CATEGORIES } from '@/lib/constants'
import { useI18n } from '@/components/i18n-provider'

interface Country {
  id: string
  name: string
  code: string
  flagUrl: string
}

export function SubmissionForm({ categoryLabels = {} }: { categoryLabels?: Record<string, string> } = {}) {
  const { t, locale } = useI18n()
  const [countries, setCountries] = useState<Country[]>([])
  const [loading, setLoading] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [countrySearch, setCountrySearch] = useState('')
  const [showCountryModal, setShowCountryModal] = useState(false)
  const [isMobile, setIsMobile] = useState(false)
  const [formData, setFormData] = useState({
    name: '',
    countryId: '',
    lightningAccepted: '',
    website: '',
    description: '',
    category: '',
    submitterEmail: ''
  })
  
  const { toast } = useToast()

  useEffect(() => {
    fetchCountries()
    
    // Mobile detection
    const checkMobile = () => {
      setIsMobile(window.innerWidth < 768)
    }
    
    checkMobile()
    window.addEventListener('resize', checkMobile)
    
    return () => {
      window.removeEventListener('resize', checkMobile)
    }
  }, [])

  const fetchCountries = async () => {
    try {
      const response = await fetch('/api/countries/all')
      if (response.ok) {
        const data = await response.json()
        let names: Intl.DisplayNames | null = null
        try { if (locale !== 'en' && locale !== 'pcm') names = new Intl.DisplayNames([locale], { type: 'region' }) } catch { names = null }
        const loc = (c: Country) => {
          const code = (c as any).code as string | undefined
          if (!names || !code || !/^[A-Za-z]{2}$/.test(code)) return c
          try { const n = names.of(code.toUpperCase()); return n && n.toUpperCase() !== code.toUpperCase() ? { ...c, name: n } : c } catch { return c }
        }
        setCountries((data as Country[]).map(loc))
      }
    } catch (error) {
      console.error('Error fetching countries:', error)
    }
  }

  const filteredCountries = countries.filter(country =>
    country.name.toLowerCase().includes(countrySearch.toLowerCase())
  )

  const handleCountrySelect = (countryId: string) => {
    setFormData({ ...formData, countryId })
    setShowCountryModal(false)
    setCountrySearch('')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    
    if (!formData.name || !formData.countryId || !formData.lightningAccepted) {
      toast({
        title: t('formMissingTitle'),
        description: t('formMissingBody'),
        variant: 'destructive'
      })
      return
    }

    setLoading(true)

    try {
      const response = await fetch('/api/submissions', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          ...formData,
          lightningAccepted: formData.lightningAccepted === 'yes',
          category: formData.category || null
        })
      })

      if (response.ok) {
        setSubmitted(true)
        toast({
          title: t('formSuccessTitle'),
          description: t('formSuccessBody'),
        })
      } else {
        const error = await response.json()
        toast({
          title: t('formFailedTitle'),
          description: error.error || t('formFailedBody'),
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error('Error submitting form:', error)
      toast({
        title: t('formFailedTitle'),
        description: t('formFailedBody'),
        variant: 'destructive'
      })
    } finally {
      setLoading(false)
    }
  }

  if (submitted) {
    return (
      <Card>
        <CardHeader className="text-center">
          <div className="mx-auto w-12 h-12 bg-green-100 rounded-full flex items-center justify-center mb-4">
            <CheckCircle className="h-6 w-6 text-green-600" />
          </div>
          <CardTitle className="text-2xl">{t('formReceivedTitle')}</CardTitle>
          <CardDescription>
            {t('formReceivedBody')}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button asChild className="w-full">
            <a href="/">{t('backToDirectory')}</a>
          </Button>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t('formBusinessInfo')}</CardTitle>
        <CardDescription>
          {t('formReviewedNote')}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Business Name */}
          <div className="space-y-2">
            <Label htmlFor="name">{t('formBusinessName')}</Label>
            <div className="space-y-1">
              <Input
                id="name"
                value={formData.name}
                onChange={(e) => {
                  const value = e.target.value.slice(0, 60) // Limit to 60 characters
                  setFormData({ ...formData, name: value })
                }}
                placeholder={t('formNamePlaceholder')}
                required
                maxLength={60}
                className={formData.name.length > 50 ? "border-yellow-400 focus:border-yellow-500" : ""}
              />
              <div className="flex justify-between items-center text-xs">
                <span className={`${
                  formData.name.length > 50 ? 'text-yellow-600' : 
                  formData.name.length > 55 ? 'text-orange-600' : 'text-gray-500'
                }`}>
                  {formData.name.length > 50 && t('formNameLong')}
                </span>
                <span className={`${
                  formData.name.length > 55 ? 'text-orange-600 font-medium' : 
                  formData.name.length > 50 ? 'text-yellow-600' : 'text-gray-500'
                }`}>
                  {formData.name.length}/60
                </span>
              </div>
            </div>
          </div>

          {/* Country Selection */}
          <div className="space-y-2">
            <Label htmlFor="country">{t('formCountry')}</Label>
            {isMobile ? (
              // Mobile: Use button with modal
              <Button
                type="button"
                variant="outline"
                className="w-full justify-between h-10 px-3 py-2"
                onClick={() => setShowCountryModal(true)}
              >
                {formData.countryId ? (
                  <div className="flex items-center gap-2">
                    {(() => {
                      const selectedCountry = countries.find(c => c.id === formData.countryId)
                      return selectedCountry ? (
                        <>
                          <div className="relative w-4 h-4">
                            <Image
                              src={selectedCountry.flagUrl}
                              alt=""
                              fill
                              className="object-cover rounded-sm"
                            />
                          </div>
                          <span className="text-left">{selectedCountry.name}</span>
                        </>
                      ) : null
                    })()}
                  </div>
                ) : (
                  <span className="text-muted-foreground">{t('formSelectCountry')}</span>
                )}
                <Search className="h-4 w-4 opacity-50" />
              </Button>
            ) : (
              // Desktop: Use regular select
              <Select 
                value={formData.countryId} 
                onValueChange={(value) => setFormData({ ...formData, countryId: value })}
              >
                <SelectTrigger>
                  <SelectValue placeholder={t('formSelectCountry')}>
                    {formData.countryId && (
                      <div className="flex items-center gap-2">
                        {(() => {
                          const selectedCountry = countries.find(c => c.id === formData.countryId)
                          return selectedCountry ? (
                            <>
                              <div className="relative w-4 h-4">
                                <Image
                                  src={selectedCountry.flagUrl}
                                  alt=""
                                  fill
                                  className="object-cover rounded-sm"
                                />
                              </div>
                              {selectedCountry.name}
                            </>
                          ) : null
                        })()}
                      </div>
                    )}
                  </SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <div className="p-2">
                    <Input
                      placeholder={t('formSearchCountries')}
                      value={countrySearch}
                      onChange={(e) => setCountrySearch(e.target.value)}
                      className="mb-2"
                    />
                  </div>
                  {filteredCountries.slice(0, 10).map((country) => (
                    <SelectItem key={country.id} value={country.id}>
                      <div className="flex items-center gap-2">
                        <div className="relative w-4 h-4">
                          <Image
                            src={country.flagUrl}
                            alt=""
                            fill
                            className="object-cover rounded-sm"
                          />
                        </div>
                        {country.name}
                      </div>
                    </SelectItem>
                  ))}
                  {filteredCountries.length > 10 && (
                    <div className="p-2 text-sm text-gray-500 text-center">
                      {t('formMoreCountries', { n: filteredCountries.length - 10 })}
                    </div>
                  )}
                </SelectContent>
              </Select>
            )}
          </div>

          {/* Category Selection */}
          <div className="space-y-2">
            <Label htmlFor="category">{t('formCategory')}</Label>
            <Select 
              value={formData.category} 
              onValueChange={(value) => setFormData({ ...formData, category: value })}
            >
              <SelectTrigger>
                <SelectValue placeholder={t('formSelectCategory')} />
              </SelectTrigger>
              <SelectContent>
                {BUSINESS_CATEGORIES.map((category) => (
                  <SelectItem key={category} value={category}>
                    {categoryLabels[category] || category}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Lightning Acceptance */}
          <div className="space-y-3">
            <Label>{t('formAcceptsLightning')}</Label>
            <RadioGroup
              value={formData.lightningAccepted}
              onValueChange={(value) => setFormData({ ...formData, lightningAccepted: value })}
              className="flex gap-6"
            >
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="yes" id="yes" />
                <Label htmlFor="yes">{t('formYes')}</Label>
              </div>
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="no" id="no" />
                <Label htmlFor="no">{t('formNo')}</Label>
              </div>
            </RadioGroup>
          </div>

          {/* Website */}
          <div className="space-y-2">
            <Label htmlFor="website">{t('formWebsite')}</Label>
            <Input
              id="website"
              type="url"
              value={formData.website}
              onChange={(e) => setFormData({ ...formData, website: e.target.value })}
              placeholder="https://example.com"
            />
          </div>

          {/* Description */}
          <div className="space-y-2">
            <Label htmlFor="description">{t('formDescription')}</Label>
            <div className="space-y-1">
              <Textarea
                id="description"
                value={formData.description}
                onChange={(e) => {
                  const value = e.target.value.slice(0, 300) // Limit to 300 characters
                  setFormData({ ...formData, description: value })
                }}
                placeholder={t('formDescPlaceholder')}
                rows={3}
                maxLength={300}
                className={formData.description.length > 250 ? "border-yellow-400 focus:border-yellow-500" : ""}
              />
              <div className="flex justify-between items-center text-xs">
                <span className={`${
                  formData.description.length > 250 ? 'text-yellow-600' : 
                  formData.description.length > 280 ? 'text-orange-600' : 'text-gray-500'
                }`}>
                  {formData.description.length > 250 && t('formDescLong')}
                </span>
                <span className={`${
                  formData.description.length > 280 ? 'text-orange-600 font-medium' : 
                  formData.description.length > 250 ? 'text-yellow-600' : 'text-gray-500'
                }`}>
                  {formData.description.length}/300
                </span>
              </div>
            </div>
          </div>

          {/* Submitter Email */}
          <div className="space-y-2">
            <Label htmlFor="email">{t('formEmail')}</Label>
            <Input
              id="email"
              type="email"
              value={formData.submitterEmail}
              onChange={(e) => setFormData({ ...formData, submitterEmail: e.target.value })}
              placeholder="your@email.com"
            />
            <p className="text-sm text-gray-500">
              {t('formEmailNote')}
            </p>
          </div>

          <Button type="submit" disabled={loading} className="w-full">
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                {t('formSubmitting')}
              </>
            ) : (
              <>
                <Send className="h-4 w-4 mr-2" />
                {t('formSubmit')}
              </>
            )}
          </Button>
        </form>
      </CardContent>
      
      {/* Mobile Country Selection Modal */}
      <Dialog open={showCountryModal} onOpenChange={setShowCountryModal}>
        <DialogContent className="w-[95vw] max-w-md mx-auto max-h-[80vh] overflow-hidden flex flex-col">
          <DialogHeader>
            <DialogTitle>{t('formSelectCountry')}</DialogTitle>
          </DialogHeader>
          <div className="flex flex-col space-y-4 flex-1 overflow-hidden">
            {/* Search Input */}
            <div className="px-4 pt-2">
              <Input
                placeholder={t('formSearchCountries')}
                value={countrySearch}
                onChange={(e) => setCountrySearch(e.target.value)}
                className="w-full"
                autoFocus
              />
            </div>
            
            {/* Country List */}
            <div className="flex-1 overflow-y-auto px-4 pb-4">
              <div className="space-y-2">
                {filteredCountries.slice(0, 50).map((country) => (
                  <Button
                    key={country.id}
                    variant="ghost"
                    className="w-full justify-start h-12 px-3"
                    onClick={() => handleCountrySelect(country.id)}
                  >
                    <div className="flex items-center gap-3">
                      <div className="relative w-6 h-6 flex-shrink-0">
                        <Image
                          src={country.flagUrl}
                          alt=""
                          fill
                          className="object-cover rounded-sm"
                        />
                      </div>
                      <span className="text-left">{country.name}</span>
                    </div>
                  </Button>
                ))}
                {filteredCountries.length === 0 && (
                  <div className="text-center py-8 text-gray-500">
                    {t('formNoCountries', { q: countrySearch })}
                  </div>
                )}
                {filteredCountries.length > 50 && (
                  <div className="text-center py-4 text-sm text-gray-500">
                    {t('formFirst50')}
                  </div>
                )}
              </div>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
