'use client'

import { useCallback, useEffect, useId, useRef, useState } from 'react'

const FLAG = 'blOverlay'

type Hist = Record<string, unknown> & { [FLAG]?: string }

function baseState(state: unknown): Hist {
  // Always merge — never replace Next's __NA / __N (or any other) fields.
  return state && typeof state === 'object' && !Array.isArray(state) ? { ...(state as Hist) } : {}
}

function isLayer(state: unknown, id: string): boolean {
  return !!state && typeof state === 'object' && (state as Hist)[FLAG] === id
}

function dropLayer(state: unknown, id: string): Hist {
  const next = baseState(state)
  if (next[FLAG] === id) delete next[FLAG]
  return next
}

function isModifiedClick(e: MouseEvent): boolean {
  return e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0
}

/** Same-tab navigations that must not be cancelled by history.back(). */
function isSameTabNavLink(el: Element | null): boolean {
  const a = el?.closest?.('a[href]') as HTMLAnchorElement | null
  if (!a) return false
  if (a.target === '_blank' || a.hasAttribute('download')) return false
  const href = a.getAttribute('href') || ''
  if (!href || href.startsWith('#') || href.toLowerCase().startsWith('javascript:')) return false
  return true
}

/**
 * Item selections that close an overlay as a side effect (menu item, select
 * option, combobox suggestion). These must release our history entry without
 * history.back(), which would race Next's router and cancel the action.
 */
function isSelectionTarget(el: Element | null): boolean {
  if (!el || typeof el.closest !== 'function') return false
  if (isSameTabNavLink(el)) return true
  if (el.closest('[role="menuitem"], [role="menuitemradio"], [role="menuitemcheckbox"]')) return true
  if (el.closest('[role="option"]')) return true
  if (el.closest('[role="listbox"]')) return true
  return false
}

/**
 * Close an overlay when the Android / browser back button is pressed, without
 * leaving the page. Pushes a same-URL history entry while open. Nested
 * overlays each push their own entry, so one back press closes only the top
 * one. Explicit dismiss (X, backdrop, Escape) pops that entry if it is current.
 * If the overlay closes because of a navigation or item selection, the entry
 * is dropped with replaceState (Next's router state is preserved) so
 * history.back() cannot cancel the navigation.
 * `replaceKey` (e.g. a product url) reuses the same entry instead of stacking.
 */
export function useBackToClose(open: boolean, onClose: () => void, replaceKey?: string): () => void {
  const reactId = useId()
  const idRef = useRef(reactId)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose
  const pushedRef = useRef(false)
  const closingRef = useRef(false)
  // True when a link/menu/option was chosen; cleanup must not history.back().
  const releasedBySelectRef = useRef(false)

  const releaseLayer = useCallback(() => {
    if (!pushedRef.current) return
    if (!isLayer(history.state, idRef.current)) return
    try {
      history.replaceState(dropLayer(history.state, idRef.current), '')
    } catch { /* ignore */ }
    pushedRef.current = false
    releasedBySelectRef.current = true
  }, [])

  const dismiss = useCallback(() => {
    if (closingRef.current) return
    if (pushedRef.current && isLayer(history.state, idRef.current)) {
      closingRef.current = true
      history.back()
      return
    }
    onCloseRef.current()
  }, [])

  useEffect(() => {
    if (!open) return
    releasedBySelectRef.current = false
    try {
      const next = { ...baseState(history.state), [FLAG]: idRef.current }
      if (isLayer(history.state, idRef.current)) history.replaceState(next, '')
      else history.pushState(next, '')
      pushedRef.current = true
      closingRef.current = false
    } catch {
      pushedRef.current = false
    }
    const onPop = () => {
      if (isLayer(history.state, idRef.current)) return
      // Close even if dismiss() already started history.back() — that path
      // only pops the entry; popstate is what actually closes the overlay.
      if (!pushedRef.current && !closingRef.current) return
      pushedRef.current = false
      closingRef.current = false
      onCloseRef.current()
    }
    // Run in capture so we drop our entry before Next/Radix handle the click
    // (and before this effect's cleanup can history.back()).
    const onPointer = (e: Event) => {
      const ev = e as MouseEvent
      if (typeof ev.button === 'number' && isModifiedClick(ev)) return
      if (!isSelectionTarget(ev.target as Element | null)) return
      releaseLayer()
    }
    // Enter inside a combobox input (search + suggestion dropdown) submits a search, i.e. a
    // navigation. Release our entry first so the cleanup below does not history.back() and
    // cancel it (that made the first Enter appear to do nothing). IME composition is ignored.
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Enter' || e.isComposing || e.keyCode === 229) return
      const el = e.target as Element | null
      if (!el || typeof el.closest !== 'function' || !el.closest('[role="combobox"]')) return
      releaseLayer()
    }
    window.addEventListener('popstate', onPop)
    document.addEventListener('pointerdown', onPointer, true)
    document.addEventListener('click', onPointer, true)
    document.addEventListener('keydown', onKey, true)
    return () => {
      window.removeEventListener('popstate', onPop)
      document.removeEventListener('pointerdown', onPointer, true)
      document.removeEventListener('click', onPointer, true)
      document.removeEventListener('keydown', onKey, true)
      if (!pushedRef.current || !isLayer(history.state, idRef.current)) return
      // Nav / item selection already dropped the flag, or should have. If we
      // still own the current entry, this close is a dismiss (click outside,
      // Radix Escape, etc.): pop so no stray entry is left.
      if (releasedBySelectRef.current) {
        releaseLayer()
        return
      }
      pushedRef.current = false
      try { history.back() } catch { /* ignore */ }
    }
  }, [open, releaseLayer])

  useEffect(() => {
    if (!open || replaceKey === undefined || !pushedRef.current) return
    if (!isLayer(history.state, idRef.current)) return
    try {
      history.replaceState({ ...baseState(history.state), [FLAG]: idRef.current }, '')
    } catch { /* ignore */ }
  }, [open, replaceKey])

  return dismiss
}

/** Bind a Radix/Vaul Root so back closes it, whether the caller controls `open` or not. */
export function useBackToCloseOpen(
  open: boolean | undefined,
  onOpenChange: ((open: boolean) => void) | undefined,
  defaultOpen?: boolean,
) {
  const [uncontrolled, setUncontrolled] = useState(!!defaultOpen)
  const isControlled = open !== undefined
  const isOpen = isControlled ? !!open : uncontrolled
  const setOpen = useCallback((next: boolean) => {
    if (!isControlled) setUncontrolled(next)
    onOpenChange?.(next)
  }, [isControlled, onOpenChange])
  useBackToClose(isOpen, () => setOpen(false))
  return { open: isOpen, onOpenChange: setOpen }
}
