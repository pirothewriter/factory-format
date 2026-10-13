export type Order = { id: string; amountCents: number };
export const getOrder = (id: string): Order => ({ id, amountCents: 1000 });
