using System.Numerics;

namespace Kidney.Optimiser;

/// <param name="Feasible">False if the floors cannot be met; the prices then show why.</param>
/// <param name="Shares">How much of each exchange is used, between 0 and 1.</param>
internal sealed record Relaxation(bool Feasible, double Value, double[] Shares, double[] EntryPrices, double[] TrioPrices, double[] FloorPrices, int Pivots);

/// <summary>
/// A revised simplex method for the relaxed problem, where part of an exchange may be used. Columns hold
/// only a few numbers each, so only the basis inverse is stored densely.
/// </summary>
/// <remarks>
/// Results are floating point and are treated as suggestions. Nothing is concluded from them until
/// <see cref="ExactPricing"/> has confirmed it in integers.
/// </remarks>
internal sealed class SimplexSolver
{
    private const double Tolerance = 1e-9;
    private const double PivotTolerance = 1e-7;
    private const int RefactorEvery = 120;
    private const int Block = 400;
    private const int StallLimit = 40;
    private const int MaxPivots = 200_000;
    private const double Nudge = 1e-5;

    private readonly PackingProblem _problem;
    private readonly int _rows;
    private readonly int[] _rowOfEntry;
    private readonly int _entryRows;
    private readonly int _limitRows;
    private readonly int _trios;
    private readonly int[][] _limitsOn;
    private readonly int[] _free;
    private readonly double[] _trueRhs;
    private readonly double[] _rhs;
    private readonly double[][] _floorRows;
    private readonly double[] _floorScale;
    private readonly bool[] _flipped;
    private readonly double _valueScale;
    private readonly double[] _tieBreak;

    // Column numbers: free exchanges, then one slack per row, then one artificial per row.
    private readonly int[] _basis;
    private readonly bool[] _inBasis;
    private double[] _inverse;
    private readonly double[] _level;
    private readonly double[] _price;
    private readonly double[] _entering;
    private int _pivots;
    private int _next;

    private SimplexSolver(PackingProblem problem, Decisions decisions, IReadOnlyList<Trio> trios, int attempt)
    {
        _problem = problem;
        _rowOfEntry = new int[problem.Entries];
        Array.Fill(_rowOfEntry, -1);
        var free = new List<int>();
        for (var c = 0; c < problem.Exchanges.Length; c++)
        {
            if (!decisions.IsFree(c))
            {
                continue;
            }

            free.Add(c);
            foreach (var member in problem.Exchanges[c].Members)
            {
                if (_rowOfEntry[member] < 0)
                {
                    _rowOfEntry[member] = _entryRows++;
                }
            }
        }

        _free = [.. free];
        _trios = trios.Count;
        _limitRows = _entryRows + _trios;
        _limitsOn = new int[_free.Length][];
        for (var i = 0; i < _free.Length; i++)
        {
            var exchange = problem.Exchanges[_free[i]];
            var limits = exchange.Members.Select(m => _rowOfEntry[m]).ToList();
            for (var t = 0; t < trios.Count; t++)
            {
                if (trios[t].AppliesTo(exchange))
                {
                    limits.Add(_entryRows + t);
                }
            }

            _limitsOn[i] = [.. limits];
        }

        var floors = problem.Floors.Length;
        _rows = _limitRows + floors;
        _trueRhs = new double[_rows];
        Array.Fill(_trueRhs, 1.0, 0, _limitRows);
        _floorRows = new double[floors][];
        _floorScale = new double[floors];
        _flipped = new bool[_rows];
        _valueScale = Scale(problem.Values);
        for (var f = 0; f < floors; f++)
        {
            SetUpFloor(f);
        }

        _rhs = Nudged();
        _tieBreak = TieBreakers(attempt);
        _basis = new int[_rows];
        _inBasis = new bool[_free.Length + 2 * _rows];
        _inverse = new double[_rows * _rows];
        _level = new double[_rows];
        _price = new double[_rows];
        _entering = new double[_rows];
    }

    private int FirstSlack => _free.Length;

    private int FirstArtificial => _free.Length + _rows;

    public static Relaxation Solve(PackingProblem problem, Decisions decisions, IReadOnlyList<Trio> trios, int attempt) =>
        new SimplexSolver(problem, decisions, trios, attempt).Run();

    /// <summary>
    /// Thousands of plans can be equally good for a goal such as "most transplants", and mixtures of them are
    /// equally good too. A tiny bonus for each exchange, different on every attempt, breaks the tie, which
    /// usually leads to a whole plan. A plan has at most half as many exchanges as entries, so the bonuses add
    /// up to less than a quarter: too little to change a whole-number result or spoil its proof.
    /// </summary>
    private double[] TieBreakers(int attempt)
    {
        var bonus = new double[_free.Length];
        for (var i = 0; i < bonus.Length; i++)
        {
            var spread = (_free[i] + 1) * 0.7548776662466927 + attempt * 0.5698402909980532 * (_free[i] % 97 + 1);
            bonus[i] = 0.5 / Math.Max(1, _problem.Entries) * (spread % 1);
        }

        return bonus;
    }

    private double Scale(long[] values)
    {
        var largest = 1L;
        foreach (var c in _free)
        {
            largest = Math.Max(largest, Math.Abs(values[c]));
        }

        return largest;
    }

    /// <summary>"At least r" is stored as "minus the sum is at most −r", flipped back if −r is negative.</summary>
    private void SetUpFloor(int f)
    {
        var floor = _problem.Floors[f];
        var needed = floor.AtLeast;
        var scale = Scale(floor.Values);
        var row = _limitRows + f;
        _floorScale[f] = scale;
        _flipped[row] = needed > 0;
        _trueRhs[row] = Math.Abs(needed) / scale;
        var sign = _flipped[row] ? 1.0 : -1.0;
        _floorRows[f] = new double[_free.Length];
        for (var i = 0; i < _free.Length; i++)
        {
            _floorRows[f][i] = sign * floor.Values[_free[i]] / scale;
        }
    }

    /// <summary>
    /// Every limit is loosened by its own tiny amount. Packing problems are full of ties, and a tie lets the
    /// method swap columns for thousands of steps without improving anything. Prices do not depend on the
    /// limits, so the proof is unaffected, and the true limits are put back before the answer is read.
    /// </summary>
    private double[] Nudged()
    {
        var nudged = new double[_rows];
        for (var r = 0; r < _rows; r++)
        {
            var amount = Nudge * (1 + (r * 0.6180339887498949 % 1));
            nudged[r] = _flipped[r] ? Math.Max(0, _trueRhs[r] - amount) : _trueRhs[r] + amount;
        }

        return nudged;
    }

    private void RestoreLevels(double[] limits)
    {
        for (var r = 0; r < _rows; r++)
        {
            var level = 0.0;
            for (var i = 0; i < _rows; i++)
            {
                level += _inverse[r * _rows + i] * limits[i];
            }

            _level[r] = level;
        }
    }

    private Relaxation Run()
    {
        var needsStart = false;
        for (var r = 0; r < _rows; r++)
        {
            _inverse[r * _rows + r] = 1;
            _level[r] = _rhs[r];
            _basis[r] = (_flipped[r] ? FirstArtificial : FirstSlack) + r;
            _inBasis[_basis[r]] = true;
            needsStart |= _flipped[r];
        }

        if (needsStart)
        {
            Optimise(starting: true);
            var missing = 0.0;
            for (var r = 0; r < _rows; r++)
            {
                missing += _basis[r] >= FirstArtificial ? _level[r] : 0;
            }

            if (missing > 1e-7)
            {
                return Result(feasible: false, scale: 1);
            }
        }

        Optimise(starting: false);
        RestoreLevels(_trueRhs);
        return Result(feasible: true, scale: _valueScale);
    }

    private double Worth(int column, bool starting)
    {
        if (starting)
        {
            return column >= FirstArtificial ? -1 : 0;
        }

        return column < FirstSlack ? (_problem.Values[_free[column]] + _tieBreak[column]) / _valueScale : 0;
    }

    private void Optimise(bool starting)
    {
        RecomputePrices(starting);
        var stalled = 0;
        while (true)
        {
            var column = Choose(starting, firstFound: stalled > StallLimit, out var gain);
            if (column < 0)
            {
                return;
            }

            if (++_pivots > MaxPivots)
            {
                throw new SolverException("The linear programme did not settle.");
            }

            LoadEntering(column);
            var row = LeavingRow(starting, firstFound: stalled > StallLimit);
            if (row < 0)
            {
                throw new SolverException("The linear programme is unbounded, which a packing problem cannot be.");
            }

            var step = _level[row] / _entering[row];
            stalled = step > Tolerance ? 0 : stalled + 1;
            Pivot(row, column, Math.Max(0, step), gain);
            if (_pivots % RefactorEvery == 0)
            {
                Refactor();
                RecomputePrices(starting);
            }
        }
    }

    /// <summary>
    /// A column that gains. It looks at one block of columns at a time, carrying on from where it last stopped,
    /// and takes the best in the first block that has any. After a long stall it takes the first column that
    /// gains anything (Bland's rule), which cannot go round in circles.
    /// </summary>
    private int Choose(bool starting, bool firstFound, out double gain)
    {
        var best = -1;
        gain = Tolerance;
        var start = firstFound ? 0 : _next;
        for (var seen = 0; seen < FirstArtificial; seen++)
        {
            if (best >= 0 && (firstFound || seen % Block == 0))
            {
                break;
            }

            var c = (start + seen) % FirstArtificial;
            _next = c + 1;
            if (_inBasis[c])
            {
                continue;
            }

            var g = Worth(c, starting) - Cost(c);
            if (g > gain)
            {
                best = c;
                gain = g;
            }
        }

        return best;
    }

    private double Cost(int column)
    {
        if (column >= FirstSlack)
        {
            var row = (column - FirstSlack) % _rows;
            var isSurplus = column < FirstArtificial && _flipped[row];
            return isSurplus ? -_price[row] : _price[row];
        }

        var cost = 0.0;
        foreach (var limit in _limitsOn[column])
        {
            cost += _price[limit];
        }

        for (var f = 0; f < _floorRows.Length; f++)
        {
            cost += _price[_limitRows + f] * _floorRows[f][column];
        }

        return cost;
    }

    private void LoadEntering(int column)
    {
        Array.Clear(_entering);
        if (column >= FirstSlack)
        {
            var row = (column - FirstSlack) % _rows;
            AddColumn(row, column < FirstArtificial && _flipped[row] ? -1 : 1);
            return;
        }

        foreach (var limit in _limitsOn[column])
        {
            AddColumn(limit, 1);
        }

        for (var f = 0; f < _floorRows.Length; f++)
        {
            AddColumn(_limitRows + f, _floorRows[f][column]);
        }
    }

    private void AddColumn(int inverseColumn, double times)
    {
        if (times == 0)
        {
            return;
        }

        for (int r = 0, at = inverseColumn; r < _rows; r++, at += _rows)
        {
            _entering[r] += times * _inverse[at];
        }
    }

    private int LeavingRow(bool starting, bool firstFound)
    {
        var best = -1;
        var bestStep = double.PositiveInfinity;
        for (var r = 0; r < _rows; r++)
        {
            var a = _entering[r];

            // An artificial still in the basis after the start is at zero and must stay there.
            if (!starting && _basis[r] >= FirstArtificial && Math.Abs(a) > PivotTolerance)
            {
                return r;
            }

            if (a <= PivotTolerance)
            {
                continue;
            }

            var step = Math.Max(0, _level[r]) / a;
            var tied = Math.Abs(step - bestStep) <= Tolerance;
            var preferred = best >= 0 && (firstFound ? _basis[r] < _basis[best] : a > _entering[best]);
            if (step < bestStep - Tolerance || (tied && preferred))
            {
                best = r;
                bestStep = step;
            }
        }

        return best;
    }

    private void Pivot(int row, int column, double step, double gain)
    {
        var pivot = _entering[row];
        var source = _inverse.AsSpan(row * _rows, _rows);
        for (var i = 0; i < source.Length; i++)
        {
            source[i] /= pivot;
        }

        for (var r = 0; r < _rows; r++)
        {
            var a = _entering[r];
            if (r == row || a == 0)
            {
                continue;
            }

            _level[r] -= a * step;
            SubtractRow(_inverse.AsSpan(r * _rows, _rows), source, a);
        }

        _level[row] = step;
        for (var i = 0; i < source.Length; i++)
        {
            _price[i] += gain * source[i];
        }

        _inBasis[_basis[row]] = false;
        _inBasis[column] = true;
        _basis[row] = column;
    }

    private void RecomputePrices(bool starting)
    {
        Array.Clear(_price);
        for (var r = 0; r < _rows; r++)
        {
            var worth = Worth(_basis[r], starting);
            if (worth == 0)
            {
                continue;
            }

            for (var i = 0; i < _rows; i++)
            {
                _price[i] += worth * _inverse[r * _rows + i];
            }
        }
    }

    /// <summary>Rebuilds the inverse from the basis columns, so that rounding errors do not pile up.</summary>
    private void Refactor()
    {
        var work = new double[_rows * _rows];
        for (var r = 0; r < _rows; r++)
        {
            WriteColumn(work, r, _basis[r]);
        }

        var inverse = new double[_rows * _rows];
        for (var i = 0; i < _rows; i++)
        {
            inverse[i * _rows + i] = 1;
        }

        for (var c = 0; c < _rows; c++)
        {
            var pivotRow = c;
            for (var r = c + 1; r < _rows; r++)
            {
                if (Math.Abs(work[r * _rows + c]) > Math.Abs(work[pivotRow * _rows + c]))
                {
                    pivotRow = r;
                }
            }

            var pivot = work[pivotRow * _rows + c];
            if (Math.Abs(pivot) < 1e-11)
            {
                throw new SolverException("The basis became singular.");
            }

            SwapAndScale(work, c, pivotRow, pivot);
            SwapAndScale(inverse, c, pivotRow, pivot);
            for (var r = 0; r < _rows; r++)
            {
                var factor = work[r * _rows + c];
                if (r == c || factor == 0)
                {
                    continue;
                }

                Subtract(work, r, c, factor);
                Subtract(inverse, r, c, factor);
            }
        }

        _inverse = inverse;
        RestoreLevels(_rhs);
    }

    private void WriteColumn(double[] matrix, int at, int column)
    {
        if (column >= FirstSlack)
        {
            var row = (column - FirstSlack) % _rows;
            matrix[row * _rows + at] = column < FirstArtificial && _flipped[row] ? -1 : 1;
            return;
        }

        foreach (var limit in _limitsOn[column])
        {
            matrix[limit * _rows + at] = 1;
        }

        for (var f = 0; f < _floorRows.Length; f++)
        {
            matrix[(_limitRows + f) * _rows + at] = _floorRows[f][column];
        }
    }

    private void SwapAndScale(double[] matrix, int row, int other, double pivot)
    {
        for (var i = 0; i < _rows; i++)
        {
            var (a, b) = (row * _rows + i, other * _rows + i);
            (matrix[a], matrix[b]) = (matrix[b] / pivot, a == b ? matrix[b] / pivot : matrix[a]);
        }
    }

    private void Subtract(double[] matrix, int row, int source, double factor) =>
        SubtractRow(matrix.AsSpan(row * _rows, _rows), matrix.AsSpan(source * _rows, _rows), factor);

    /// <summary>Nearly all the time goes here, so it uses the processor's vector registers.</summary>
    private static void SubtractRow(Span<double> target, ReadOnlySpan<double> source, double factor)
    {
        var wide = Vector<double>.Count;
        var i = 0;
        var factors = new Vector<double>(factor);
        for (; i <= target.Length - wide; i += wide)
        {
            (new Vector<double>(target[i..]) - factors * new Vector<double>(source[i..])).CopyTo(target[i..]);
        }

        for (; i < target.Length; i++)
        {
            target[i] -= factor * source[i];
        }
    }

    private Relaxation Result(bool feasible, double scale)
    {
        var shares = new double[_problem.Exchanges.Length];
        var value = 0.0;
        for (var r = 0; r < _rows; r++)
        {
            if (_basis[r] < FirstSlack)
            {
                var c = _free[_basis[r]];
                shares[c] = _level[r];
                value += _level[r] * _problem.Values[c];
            }
        }

        var entryPrices = new double[_problem.Entries];
        for (var e = 0; e < entryPrices.Length; e++)
        {
            entryPrices[e] = _rowOfEntry[e] >= 0 ? _price[_rowOfEntry[e]] * scale : 0;
        }

        var trioPrices = new double[_trios];
        for (var t = 0; t < _trios; t++)
        {
            trioPrices[t] = _price[_entryRows + t] * scale;
        }

        var floorPrices = new double[_floorRows.Length];
        for (var f = 0; f < floorPrices.Length; f++)
        {
            var row = _limitRows + f;
            floorPrices[f] = (_flipped[row] ? -_price[row] : _price[row]) * scale / _floorScale[f];
        }

        return new Relaxation(feasible, value, shares, entryPrices, trioPrices, floorPrices, _pivots);
    }
}

/// <summary>The optimiser could not finish. It never returns a plan it cannot prove.</summary>
public sealed class SolverException(string message) : Exception(message);
