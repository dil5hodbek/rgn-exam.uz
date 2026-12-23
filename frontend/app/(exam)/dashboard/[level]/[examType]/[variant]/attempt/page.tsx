import { ExamRunner } from "@/components/exam/exam-runner";
export default async function AttemptPage({ params, searchParams }: { params: Promise<{ level: string; examType: string; variant: string }>; searchParams: Promise<{ attempt?: string }> }) {
  const { level, examType, variant } = await params;
  const { attempt } = await searchParams;
  return <ExamRunner initialAttemptId={attempt} testId={variant} resultBasePath={`/dashboard/${level}/${examType}/${variant}/result`} />;
}
