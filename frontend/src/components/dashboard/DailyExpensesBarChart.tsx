import React from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

type DailyExpense = {
  date: string;
  amount: number;
};

type DailyExpensesBarChartProps = {
  data: DailyExpense[];
};

export const DailyExpensesBarChart: React.FC<DailyExpensesBarChartProps> = ({ data }) => {
  const chartData = data.map((item) => ({
    dateLabel: new Date(item.date).getDate().toString(),
    amount: item.amount,
  }));

  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={chartData} barSize={10}>
        <XAxis dataKey="dateLabel" tick={{ fontSize: 10 }} />
        <YAxis tick={{ fontSize: 10 }} />
        <Tooltip />
        <Bar dataKey="amount" fill="#2563eb" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
};
