import { Upload } from 'lucide-react'
import { useState, type ChangeEvent } from 'react'

const ALLOWED_TYPES = new Set([
  'image/jpeg',
  'image/png',
  'image/webp',
  'application/pdf',
])
const MAX_BYTES = 10 * 1024 * 1024

export function FileUploadField({
  onFileSelected,
  accept = 'image/jpeg,image/png,image/webp,application/pdf',
  allowPdf = true,
  label = 'Choose file (JPEG, PNG, WebP, or PDF, max 10 MB)',
  disabled = false,
}: {
  onFileSelected: (file: File) => void | Promise<void>
  accept?: string
  allowPdf?: boolean
  label?: string
  disabled?: boolean
}) {
  const [error, setError] = useState<string | null>(null)
  const [selectedName, setSelectedName] = useState<string | null>(null)

  const handleFile = async (file: File | undefined) => {
    if (!file) return
    if (file.size === 0) {
      setError('Selected file is empty.')
      return
    }
    if (file.size > MAX_BYTES) {
      setError('File exceeds 10 MB maximum size.')
      return
    }
    const validType = allowPdf
      ? ALLOWED_TYPES.has(file.type)
      : file.type.startsWith('image/') && ALLOWED_TYPES.has(file.type)
    if (!validType) {
      setError('Unsupported file format.')
      return
    }
    setError(null)
    setSelectedName(file.name)
    await onFileSelected(file)
  }

  const onChange = (e: ChangeEvent<HTMLInputElement>) => {
    void handleFile(e.target.files?.[0])
  }

  return (
    <div className="space-y-1.5">
      <label
        className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-[var(--radius-card)] border-2 border-dashed p-5 text-center text-sm"
        style={{
          borderColor: error ? 'var(--color-danger)' : 'var(--color-border)',
          backgroundColor: 'var(--color-surface-alt)',
        }}
      >
        <Upload className="h-5 w-5" style={{ color: 'var(--color-primary)' }} />
        <span className="font-medium">{label}</span>
        {selectedName && (
          <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
            {selectedName}
          </span>
        )}
        <input
          type="file"
          accept={accept}
          onChange={onChange}
          disabled={disabled}
          className="sr-only"
        />
      </label>
      {error && (
        <p role="alert" className="text-xs" style={{ color: 'var(--color-danger)' }}>
          {error}
        </p>
      )}
    </div>
  )
}
