
import { useEffect, useState, RefObject } from 'react'

interface UseIntersectionObserverOptions {
  threshold?: number | number[]
  root?: Element | null
  rootMargin?: string
}

export function useIntersectionObserver(
  elementRef: RefObject<Element>,
  options: UseIntersectionObserverOptions = {}
): boolean {
  const [isVisible, setIsVisible] = useState(false)

  useEffect(() => {
    const element = elementRef.current
    
    if (!element || typeof window === 'undefined') {
      console.log('Element or window not available:', { element, window: typeof window })
      return
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          console.log('Intersection observer triggered:', {
            isIntersecting: entry.isIntersecting,
            intersectionRatio: entry.intersectionRatio,
            targetId: entry.target.id || entry.target.className,
            rootBounds: entry.rootBounds,
            boundingClientRect: entry.boundingClientRect
          })
          
          // Only update if there's a meaningful change
          if (entry.isIntersecting !== isVisible) {
            setIsVisible(entry.isIntersecting)
          }
        })
      },
      {
        threshold: options.threshold ?? 0.1,
        root: options.root ?? null,
        rootMargin: options.rootMargin ?? '200px'
      }
    )

    console.log('Setting up intersection observer:', {
      element,
      threshold: options.threshold ?? 0.1,
      rootMargin: options.rootMargin ?? '200px'
    })
    
    observer.observe(element)

    return () => {
      console.log('Cleaning up observer for element')
      if (element) {
        observer.unobserve(element)
      }
      observer.disconnect()
    }
  }, [elementRef.current, options.threshold, options.root, options.rootMargin])

  return isVisible
}
