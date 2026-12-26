import { previewCard } from "@/components/passport/preview-card";

/** Picture without any personal details, for share links and passports that are not public. */
export async function GET() {
  return previewCard(null);
}
