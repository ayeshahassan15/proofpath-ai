import { previewCard } from "@/components/passport/preview-card";
import { getPreview } from "@/lib/passport-preview";

export async function GET(_req: Request, { params }: { params: Promise<{ slug: string }> }) {
  return previewCard(await getPreview((await params).slug));
}
