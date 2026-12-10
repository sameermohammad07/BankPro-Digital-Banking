import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
} from "recharts";

export default function CashflowChart({ data, money }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data}>
        <defs>
          <linearGradient id="cashin" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#39b99a" stopOpacity={0.2} />
            <stop offset="95%" stopColor="#39b99a" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="cashout" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#4784ee" stopOpacity={0.17} />
            <stop offset="95%" stopColor="#4784ee" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="#edf0f4" vertical={false} />
        <XAxis
          dataKey="key"
          axisLine={false}
          tickLine={false}
          tick={{ fill: "#95a2b3", fontSize: 11 }}
          dy={10}
        />
        <Tooltip
          formatter={(value) => money(value)}
          contentStyle={{
            border: "1px solid #e8edf3",
            borderRadius: 12,
            fontSize: 12,
          }}
        />
        <Area
          type="monotone"
          dataKey="incoming"
          name="Money in"
          stroke="#36b797"
          strokeWidth={2.2}
          fill="url(#cashin)"
        />
        <Area
          type="monotone"
          dataKey="outgoing"
          name="Money out"
          stroke="#5789e5"
          strokeWidth={2.2}
          fill="url(#cashout)"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
