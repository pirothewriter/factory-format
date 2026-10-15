import type { Order } from "./api";
export const OrderView = (o: Order) => `${o.id}: ${o.amountCents}`;
