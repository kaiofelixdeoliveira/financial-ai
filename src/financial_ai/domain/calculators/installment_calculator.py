from decimal import Decimal, ROUND_HALF_EVEN


class InstallmentCalculator:
    """Price (Tabela Price) formula installment calculator using exact Decimal arithmetic."""

    @staticmethod
    def calculate(pv: Decimal, i: Decimal, n: int) -> Decimal:
        """
        Compute monthly installment using Price formula.

        PMT = PV * [i * (1+i)^n] / [(1+i)^n - 1]
        Zero-rate special case: PMT = PV / n

        Args:
            pv: Present value (principal), must be > 0, Decimal only
            i: Monthly interest rate as decimal (e.g. Decimal("0.02")), must be >= 0, Decimal only
            n: Number of installments, must be >= 1

        Returns:
            Monthly installment rounded to 4 decimal places with ROUND_HALF_EVEN

        Raises:
            ValueError: if pv <= 0, i < 0, n < 1, or any input is a float
        """
        if isinstance(pv, float) or isinstance(i, float):
            raise ValueError("float inputs are not allowed; use Decimal to prevent precision loss")
        if not isinstance(pv, Decimal):
            raise ValueError(f"pv must be Decimal, got {type(pv).__name__}")
        if not isinstance(i, Decimal):
            raise ValueError(f"i must be Decimal, got {type(i).__name__}")
        if pv <= Decimal("0"):
            raise ValueError(f"pv must be > 0, got {pv}")
        if i < Decimal("0"):
            raise ValueError(f"i must be >= 0, got {i}")
        if not isinstance(n, int) or n < 1:
            raise ValueError(f"n must be an integer >= 1, got {n}")

        quantize_target = Decimal("0.0001")

        if i == Decimal("0"):
            return (pv / Decimal(n)).quantize(quantize_target, rounding=ROUND_HALF_EVEN)

        one_plus_i_pow_n = (Decimal("1") + i) ** n
        numerator = pv * i * one_plus_i_pow_n
        denominator = one_plus_i_pow_n - Decimal("1")
        return (numerator / denominator).quantize(quantize_target, rounding=ROUND_HALF_EVEN)
