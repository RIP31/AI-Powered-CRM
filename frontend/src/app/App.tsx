import { QueryClientProvider } from '@tanstack/react-query'
import { useEffect } from 'react'
import { RouterProvider } from 'react-router'
import { Toaster } from 'sonner'

import { bootstrapSession } from '@/features/auth/api'

import { queryClient } from './queryClient'
import { router } from './router'

export function App() {
  useEffect(() => {
    void bootstrapSession()
  }, [])
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster position="top-right" richColors closeButton />
    </QueryClientProvider>
  )
}
