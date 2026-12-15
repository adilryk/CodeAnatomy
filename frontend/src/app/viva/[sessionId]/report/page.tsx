import { VivaReport } from "./VivaReport";

export default async function ReportPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return <VivaReport sessionId={sessionId} />;
}
