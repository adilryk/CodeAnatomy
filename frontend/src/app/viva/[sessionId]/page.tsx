import { VivaSessionView } from "./VivaSessionView";

export default async function VivaPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return <VivaSessionView sessionId={sessionId} />;
}
