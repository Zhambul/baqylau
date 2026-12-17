/// <reference types="svelte" />
/// <reference types="vite/client" />

// eslint-disable-next-line @typescript-eslint/consistent-type-definitions -- Vite merges this interface with its own.
interface ImportMetaEnv {
  readonly FINICKY_INSTALLED: boolean;
}
