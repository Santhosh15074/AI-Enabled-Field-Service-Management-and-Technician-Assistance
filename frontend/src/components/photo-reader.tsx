import { useEffect, useRef, useState } from 'react'
import { AlertCircleIcon, CameraIcon, Loader2Icon, ShieldAlertIcon, SparklesIcon, XIcon } from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useReadPhoto, type PhotoReading } from '@/lib/requests'

/** "Take or upload a photo" on the new-request form: Gemini reads the error display, nameplate or
 * fault (app.ml.photo) and the form fills itself in from the reading. Nothing is submitted until the
 * person presses submit, so a wrong reading costs nothing but an edit. If the photo can't be read,
 * the error says so and the form works as before. */
export function PhotoReader({
  description,
  customerId,
  onRead,
  onUseDescription,
}: {
  /** What's typed so far: sent as a note with the photo, and compared with the drafted complaint. */
  description: string
  /** For staff raising a request on someone's behalf, so the photo can match their equipment. */
  customerId?: number
  onRead: (reading: PhotoReading) => void
  onUseDescription: (complaint: string) => void
}) {
  const readPhoto = useReadPhoto()
  const input = useRef<HTMLInputElement>(null)
  const [preview, setPreview] = useState<string | null>(null)

  // The object URL holds the whole photo in memory until it's revoked.
  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview])

  function choose(file: File | undefined) {
    if (!file) return
    setPreview(URL.createObjectURL(file))
    readPhoto.mutate({ photo: file, note: description, customerId }, { onSuccess: onRead })
  }

  function clear() {
    setPreview(null)
    readPhoto.reset()
  }

  const reading = readPhoto.data
  const identified = reading
    ? [
        reading.equipment_type,
        [reading.brand, reading.model_number].filter(Boolean).join(' '),
        reading.serial_number && `S/N ${reading.serial_number}`,
      ].filter(Boolean)
    : []

  return (
    <div className="flex flex-col gap-3">
      <input
        ref={input}
        type="file"
        accept="image/*"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          choose(e.target.files?.[0])
          e.target.value = '' // so choosing the same photo again still fires
        }}
      />
      <Button
        type="button"
        variant="outline"
        className="self-start"
        disabled={readPhoto.isPending}
        onClick={() => input.current?.click()}
      >
        {readPhoto.isPending ? <Loader2Icon className="animate-spin" aria-hidden="true" /> : <CameraIcon aria-hidden="true" />}
        {readPhoto.isPending ? 'Reading the photo…' : preview ? 'Try another photo' : 'Take or upload a photo'}
      </Button>
      {!preview && (
        <p className="-mt-1 text-xs text-muted-foreground">
          A photo of the error on the display, the sticker with the model number, or the fault itself. AI fills in the form
          for you to check.
        </p>
      )}

      {preview && (
        <div className="rounded-lg border border-dashed border-amber-500/50 bg-amber-500/5 p-3" aria-live="polite">
          <div className="flex items-start gap-3">
            <img src={preview} alt="The photo you chose" className="size-20 shrink-0 rounded-md object-cover" />
            <div className="min-w-0 flex-1 text-sm">
              {readPhoto.isPending && <p className="text-muted-foreground">Reading the photo…</p>}
              {readPhoto.isError && (
                <Alert variant="destructive">
                  <AlertCircleIcon aria-hidden="true" />
                  <AlertDescription>{readPhoto.error.message}</AlertDescription>
                </Alert>
              )}
              {reading && (
                <>
                  <p className="flex items-center gap-1.5 font-medium">
                    <SparklesIcon className="size-4 text-amber-600 dark:text-amber-400" aria-hidden="true" />
                    Read by AI, check it before submitting
                  </p>
                  {reading.what_is_visible && <p className="mt-1 text-muted-foreground">{reading.what_is_visible}</p>}
                  {(identified.length > 0 || reading.error_code) && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {identified.map((item) => (
                        <Badge key={item} variant="secondary">
                          {item}
                        </Badge>
                      ))}
                      {reading.error_code && <Badge variant="outline">Error {reading.error_code}</Badge>}
                    </div>
                  )}
                  {reading.likely_causes.length > 0 && (
                    <>
                      <p className="mt-2 text-xs font-medium">Likely causes</p>
                      <ul className="mt-0.5 list-disc pl-4 text-xs text-muted-foreground">
                        {reading.likely_causes.map((cause) => (
                          <li key={cause}>{cause}</li>
                        ))}
                      </ul>
                    </>
                  )}
                  {reading.complaint !== description && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="mt-3"
                      onClick={() => onUseDescription(reading.complaint)}
                    >
                      Use this description
                    </Button>
                  )}
                </>
              )}
            </div>
            <Button type="button" variant="ghost" size="icon" className="size-7 shrink-0" onClick={clear} aria-label="Remove photo">
              <XIcon aria-hidden="true" />
            </Button>
          </div>
          {reading?.safety_warning && (
            <Alert variant="destructive" className="mt-3">
              <ShieldAlertIcon aria-hidden="true" />
              <AlertDescription>{reading.safety_warning}</AlertDescription>
            </Alert>
          )}
        </div>
      )}
    </div>
  )
}
