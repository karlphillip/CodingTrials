"""Greedy prototypes for the C++ and graphics repair projects."""

STARTERS = (
    """
int n = x.size() * x.front().size();
return {4 * n + 3 * ((n + 7) / 8), 1};
""",
    """
int total = 0;
for (int i = 0; i < int(x.size()); i += 4) {
    int peak = 0, end = std::min(i + 4, int(x.size()));
    for (int k = i; k < end; k++)
        peak = std::max(peak, *std::max_element(x[k].begin(), x[k].end()));
    total += 5 + (end - i) * x[0].size() * std::bit_width(unsigned(peak));
}
return {mode ? 8 * ((total + 7) / 8) : total, 1};
""",
    """
int cost = 0;
for (const auto &row : x) {
    auto [lo, hi] = std::minmax_element(row.begin(), row.end());
    cost += 7 + row.size() * std::bit_width(unsigned(*hi - *lo));
}
return {cost + 4 * (int(x.size()) - 1), 1};
""",
    """
int a = 0, b = x[0].size() - 1, sum = 0;
for (auto &row : x) {
    std::tuple<int, int, int> best{1000, 0, 0};
    for (int i = std::max(0, a - 1); i <= a + 1; i++)
        for (int j = std::max(i + 1, b - 1); j <= std::min(b + 1, int(row.size()) - 1); j++)
            best = std::min(best,
                            std::tuple{row[i] + row[j] + 2 * std::abs(j - i - b + a), i, j});
    int cost;
    std::tie(cost, a, b) = best;
    sum += cost;
}
return {sum, 1};
""",
)
