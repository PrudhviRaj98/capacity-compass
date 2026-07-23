/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Absolute API origin. Left unset in production, where the API is same-origin. */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
