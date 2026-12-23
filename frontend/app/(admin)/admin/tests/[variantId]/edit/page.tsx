import { TestBuilder } from "@/components/admin/test-builder";
export default async function EditTest({ params }: { params: Promise<{ variantId: string }> }) { return <TestBuilder variantId={(await params).variantId} />; }
