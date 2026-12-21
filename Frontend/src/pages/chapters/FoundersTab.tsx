import { Camera } from "lucide-react"
import type { Founder } from "../../services/chapters"
import { processImage } from "./data"
import { btnSmallPrimary, btnSoft } from "./styles"
import { PhotoBox } from "./ui"
import type { ToastFn } from "./useChaptersData"

export default function FoundersTab(props: {
  founders: Founder[]
  canEdit: boolean
  onAdd: () => void
  onEdit: (id: string) => void
  onSavePhoto: (founder: Founder) => Promise<unknown>
  toast: ToastFn
}) {
  const { founders, canEdit, onAdd, onEdit, onSavePhoto, toast } = props

  const changePhoto = (founder: Founder, input: HTMLInputElement) => {
    const file = input.files?.[0]
    input.value = ""
    if (!file) return
    processImage(file)
      .then((photo) => onSavePhoto({ ...founder, photo }))
      .then(() => toast("Photo added"))
      .catch((error: unknown) => toast(error instanceof Error ? error.message : "Could not save the photo"))
  }

  return (
    <div className="mx-auto max-w-7xl px-4 pb-16 pt-8 sm:px-6">
      <h2 className="font-display text-xl font-extrabold text-[#f5b927] sm:text-2xl">The Founding Team</h2>
      <p className="mt-2.5 max-w-2xl text-base text-white/85">
        The officers who incorporated Fortune Intern Network and ratified the Campus Chapter Constitution. This
        registry is independent of chapter boards.
      </p>
      {canEdit ? (
        <div className="mt-4 flex flex-wrap gap-2.5">
          <button type="button" className={btnSmallPrimary} onClick={onAdd}>
            + Add Founding Member
          </button>
        </div>
      ) : null}

      <div className="mt-5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
        {founders.map((f) => (
          <article key={f.id} className="rounded-2xl border border-white/20 bg-white/5 p-3 text-center sm:p-4">
            <div className="relative mx-auto mb-3.5 h-28 w-28">
              <PhotoBox
                photo={f.photo}
                name={f.name || f.title}
                className="h-28 w-28 rounded-full border-[3px] border-accent"
                textClass="text-3xl"
              />
              {canEdit ? (
                <label
                  className="absolute inset-0 cursor-pointer rounded-full focus-within:ring-2 focus-within:ring-primary"
                  title="Change photo"
                >
                  <span className="sr-only">Change photo for {f.name || f.title}</span>
                  <span
                    aria-hidden="true"
                    className="absolute bottom-0 right-0 flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-primary text-sm text-white"
                  >
                    <Camera className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <input
                    type="file"
                    accept="image/*"
                    className="sr-only"
                    onChange={(event) => changePhoto(f, event.currentTarget)}
                  />
                </label>
              ) : null}
            </div>
            <h3 className="font-display text-lg font-bold text-[#f5b927]">{f.name || "Seat open"}</h3>
            <span
              className={`mt-1.5 inline-block rounded-full border px-3 py-1 text-[11px] font-extrabold uppercase tracking-wide ${
                f.name
                  ? "border-[#f5b927]/50 bg-[#f5b927]/15 text-[#f5b927]"
                  : "border-white/30 bg-white/10 text-white"
              }`}
            >
              {f.title}
            </span>
            {f.bio ? <p className="mt-2.5 text-sm leading-relaxed text-white/85">{f.bio}</p> : null}
            <div className="mt-3 flex flex-wrap justify-center gap-2">
              {canEdit && f.email ? (
                <a
                  href={`mailto:${f.email}`}
                  className="rounded-full border border-white/30 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20"
                >
                  Email
                </a>
              ) : null}
              {canEdit && f.phone ? (
                <a
                  href={`tel:${f.phone.replace(/\s/g, "")}`}
                  className="rounded-full border border-white/30 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20"
                >
                  Call
                </a>
              ) : null}
            </div>
            {canEdit ? (
              <div className="mt-3.5">
                <button type="button" className={btnSoft} onClick={() => onEdit(f.id)}>
                  Edit profile
                </button>
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </div>
  )
}
