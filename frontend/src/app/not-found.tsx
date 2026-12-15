import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" className="flex min-h-full flex-col items-center justify-center gap-3 p-6 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <Link href="/" className="text-primary underline">Analyze a repository</Link>
    </main>
  );
}
