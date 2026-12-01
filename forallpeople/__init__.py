"""
The SI Units: "For all people, for all time"

A module to model the seven SI base units:

                    kg

            cd               m


                    SI
         mol                    s



               K           A

  ...and other derived and non-SI units for practical calculations.
"""

#    Copyright 2020 Connor Ferster

#    Licensed under the Apache License, Version 2.0 (the "License");
#    you may not use this file except in compliance with the License.
#    You may obtain a copy of the License at

#        http://www.apache.org/licenses/LICENSE-2.0

#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS,
#    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#    See the License for the specific language governing permissions and
#    limitations under the License.
from __future__ import annotations

__version__ = "4.0.0"

from dataclasses import dataclass
from fractions import Fraction
from numbers import Integral, Real
from typing import Union, Optional
from forallpeople.dimensions import Dimensions
import forallpeople.physical_helper_functions as phf
import forallpeople.tuplevector as vec
from forallpeople.environment import Environment
from forallpeople.parsing import UnitParseError
import math
import builtins
import os
import sys
import warnings

NUMBER = (int, float)
SERIALIZATION_TAG = "__physical__"
SERIALIZATION_VERSION = 1


def _is_array(value):
    """
    Returns True if 'value' is array-like and handles its own operators (e.g. numpy
    arrays, pandas Series). numpy scalars are treated as numbers.
    """
    return hasattr(type(value), "__array_ufunc__") and not isinstance(value, Real)


# The escape hatch for the bare display of defined units (4.0): when True, a
# defined unit shows its number again ("1 kN" rather than "kN"). Set with
# legacy_unit_repr() or the environment variable below; removed in 5.0.
LEGACY_UNIT_REPR_ENV_VAR = "FORALLPEOPLE_LEGACY_UNIT_REPR"
_LEGACY_UNIT_REPR_WARNING = (
    "The legacy display of defined units ('1 kN' rather than 'kN') is a "
    "temporary escape hatch and will be removed in forallpeople 5.0."
)
_legacy_unit_repr = os.environ.get(LEGACY_UNIT_REPR_ENV_VAR, "").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)
if _legacy_unit_repr:
    warnings.warn(_LEGACY_UNIT_REPR_WARNING, FutureWarning, stacklevel=2)


def legacy_unit_repr(enabled: bool = True) -> None:
    """
    Show defined units with their number, as before forallpeople 4.0: "1 kN"
    rather than "kN" (for documents that must regenerate unchanged). The
    environment variable FORALLPEOPLE_LEGACY_UNIT_REPR=1 does the same without
    a code change. This escape hatch is temporary: it will be removed in 5.0.
    """
    global _legacy_unit_repr
    if enabled:
        warnings.warn(_LEGACY_UNIT_REPR_WARNING, FutureWarning, stacklevel=2)
    _legacy_unit_repr = bool(enabled)


def _serialize_factor(factor: Union[int, float, Fraction]) -> Union[int, float, str]:
    """
    Returns 'factor' as an int if it is a whole number, as an exact "n/d" str if
    it is any other Fraction, and as a float otherwise.
    """
    if isinstance(factor, Fraction):
        if factor.denominator == 1:
            return factor.numerator
        return str(factor)
    return _int_if_integral(factor)


def _int_if_integral(x: Union[int, float]) -> Union[int, float]:
    """
    Returns 'x' as an int if it is a whole number, otherwise 'x' unchanged.
    """
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


@dataclass(frozen=True)
class Display:
    """
    How a Physical is displayed (see Physical.display): 'magnitude' is the
    number shown, in 'unit', and magnitude == value * 'factor', where value is
    the SI value. 'factor' is a Fraction (exact) for a defined unit or an SI
    prefix, an int for 1, and a float only after a non-integer power.
    """

    magnitude: float
    unit: str
    factor: Union[int, float, Fraction]


class Physical(object):
    """
    A class that defines any physical quantity that can be described
    within the BIPM SI unit system.

    'is_unit' is True for a unit defined by the environment (kN, mm) and the SI
    base units: such a unit displays as its unit alone ("kN", not "1 kN"). It
    is never set on the result of a calculation, so 1 * kN shows "1 kN". It is
    not part of the quantity: it is ignored by ==, hash() and serialization.
    """

    __slots__ = ("value", "dimensions", "factor", "precision", "prefixed", "is_unit")

    def __init__(
        self,
        value: float,
        dimensions: Dimensions,
        factor: float,
        precision: int = 3,
        prefixed: str = "",
        is_unit: bool = False,
    ):
        """Constructor"""
        super(Physical, self).__setattr__("value", float(value))
        super(Physical, self).__setattr__("dimensions", dimensions)
        super(Physical, self).__setattr__("factor", factor)
        super(Physical, self).__setattr__("precision", precision)
        super(Physical, self).__setattr__("prefixed", prefixed)
        super(Physical, self).__setattr__("is_unit", bool(is_unit))

    ### API Methods ###
    @property
    def latex(self) -> str:
        return self._repr_latex_()

    @property
    def html(self) -> str:
        return self._repr_html_()

    def prefix(self, prefixed: str = "") -> Physical:
        """
        Return a Physical instance with 'prefixed' property set to 'prefix'
        if 'prefixed' is set to "unity" then the unit will be forced into its
        unprefixed state.
        """
        if self.factor != 1:
            raise AttributeError(
                "Cannot set a prefix on a Physical if it has a factor."
            )
        # check if eligible for prefixing; do not rely on __repr__ to ignore it
        return Physical(
            self.value,
            self.dimensions,
            self.factor,
            self.precision,
            prefixed,
            self.is_unit,
        )

    @property
    def repr(self) -> str:
        """
        Returns a traditional Python string representation of the Physical instance.
        """
        repr_str = (
            "Physical(value={}, dimensions={}, factor={:.5}, precision={}, prefixed={})"
        )
        factor = float(self.factor)
        if self.factor == 1:
            repr_str = "Physical(value={}, dimensions={}, factor={}, precision={}, prefixed={})"
            factor = 1
        return repr_str.format(
            self.value, self.dimensions, factor, self.precision, self.prefixed
        )  # check

    def round(self, n: int):
        """
        Returns a new Physical with a new precision, 'n'. Precision controls
        the number of decimal places displayed in repr and str.
        """
        warnings.warn(
            "Using .round() is going to be deprecated. "
            "Use Python's built-in round() function instead.",
            DeprecationWarning,
        )
        return round(self, n)

    def split(self, base_value: bool = True) -> tuple:
        """
        Returns a tuple separating the value of `self` with the units of `self`.
        If base_value is True, then the value will be the value in base units. If False, then
        the apparent value of `self` will be used.

        This method is to allow flexibility in working with Physical instances when working
        with numerically optimized libraries such as numpy which cannot accept non-numerical
        objects in some of their operations (such as in matrix inversion).
        """
        if base_value:
            return (
                self.value * float(self.factor),
                Physical(
                    1 / float(self.factor), self.dimensions, self.factor, self.precision
                ),
            )
        return (float(self), Physical(1, self.dimensions, self.factor, self.precision))

    def to_dict(self) -> dict:
        """
        Returns a JSON-compatible dict that fully describes the Physical instance.
        The five slots ("value", "dimensions", "factor", "precision", "prefixed")
        are the data; "value" is always in SI base units. "factor" is written as an
        exact "n/d" str when it is a non-integer Fraction. "environment" is the name
        of the active environment (omitted if none is loaded) and "display" is the
        str of the instance in it; both are provided for readers of the JSON and
        are ignored by .from_dict().
        """
        data = {
            SERIALIZATION_TAG: SERIALIZATION_VERSION,
            "value": self.value,
            "dimensions": [_int_if_integral(dim) for dim in self.dimensions],
            "factor": _serialize_factor(self.factor),
            "precision": self.precision,
            "prefixed": self.prefixed,
        }
        if environment._env_name is not None:
            data["environment"] = environment._env_name
        data["display"] = str(self)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Physical:
        """
        Returns a Physical instance from a dict created by .to_dict(). No
        environment is required: the dict is self-contained, and its
        "environment" is not loaded (the ymprint plugin's decoder does that). Raises ValueError
        naming the offending field if 'data' is not a valid serialized Physical.
        """
        if not isinstance(data, dict):
            raise ValueError(f"Expected a dict to load a Physical, not {type(data)}.")
        version = data.get(SERIALIZATION_TAG)
        if version != SERIALIZATION_VERSION:
            raise ValueError(
                f"'{SERIALIZATION_TAG}': expected format version {SERIALIZATION_VERSION}, "
                f"got {version!r}."
            )

        if "value" not in data:
            raise ValueError("'value': missing from serialized Physical.")
        value = data["value"]
        if isinstance(value, bool) or not isinstance(value, NUMBER):
            raise ValueError(f"'value': must be a number, not {value!r}.")

        dims = data.get("dimensions")
        if (
            not isinstance(dims, (list, tuple))
            or len(dims) != 7
            or any(isinstance(d, bool) or not isinstance(d, NUMBER) for d in dims)
        ):
            raise ValueError(
                "'dimensions': must be a list of 7 numbers in the order "
                f"(kg, m, s, A, cd, K, mol), not {dims!r}."
            )

        factor = data.get("factor", 1)
        if isinstance(factor, str):
            try:
                factor = Fraction(factor)
            except ValueError:
                raise ValueError(
                    f"'factor': must be a number or an 'n/d' str, not {factor!r}."
                ) from None
        elif isinstance(factor, bool) or not isinstance(factor, NUMBER):
            raise ValueError(
                f"'factor': must be a number or an 'n/d' str, not {factor!r}."
            )

        precision = data.get("precision", 3)
        if isinstance(precision, bool) or not isinstance(precision, int):
            raise ValueError(f"'precision': must be an int, not {precision!r}.")

        prefixed = data.get("prefixed", "")
        if not isinstance(prefixed, str):
            raise ValueError(f"'prefixed': must be a str, not {prefixed!r}.")

        return cls(
            value,
            Dimensions(*(_int_if_integral(d) for d in dims)),
            factor,
            precision,
            prefixed,
        )

    def sqrt(self, n: Union[int, float] = 2):
        """
        Returns a Physical instance that represents the square root of `self`.
        `n` can be set to an alternate number to compute an alternate root (e.g. 3.0 for cube root)
        """
        return self ** (1 / n)

    def to(self, unit_name="") -> Optional[Physical]:
        """
        Returns a Physical instance representing self converted into one of the available
        conversion units for its dimension.
        If .to() is called without any arguments, then it will return None and instead
        print a list of available conversion units.
        """
        dims = self.dimensions
        env_dims = environment.units_by_dimension
        derived = env_dims()["derived"]
        defined = env_dims()["defined"]
        power, dims_orig = phf._powers_of_derived(dims, env_dims)
        if not unit_name:
            print("Available units to convert to: ")
            for key in derived.get(dims_orig, {}):
                print(key)
            for key in defined.get(dims_orig, {}):
                print(key)

        if unit_name:
            defined_match = defined.get(dims_orig, {}).get(unit_name, {})
            derived_match = derived.get(dims_orig, {}).get(unit_name, {})
            unit_match = defined_match or derived_match
            if not unit_match:
                warnings.warn(f"No unit defined for '{unit_name}' on {self}.")
            new_factor = unit_match.get("Factor", 1) ** Fraction(power)
            return Physical(self.value, self.dimensions, new_factor, self.precision)

    def si(self):
        """
        Return a new Physical instance with self.factor set to 1, thereby returning
        the instance to SI units display.
        """
        return Physical(self.value, self.dimensions, 1, self.precision)

    ### repr Methods (the "workhorse" of Physical) ###

    def __repr__(self):
        return self._repr_template_()

    def _repr_html_(self):
        return self._repr_template_(template="html")

    def _repr_markdown_(self):
        return self._repr_template_(template="html")

    def _repr_latex_(self):
        return self._repr_template_(template="latex")

    def display(self, template: str = "") -> Display:
        """
        Returns how the instance is displayed, as a Display: the number shown
        ('magnitude'), the unit it is shown in ('unit') and the 'factor' that
        relates them to the SI value: magnitude == value * factor.

        The factor includes any SI prefix (1000 for mm), and is an exact
        Fraction for a defined unit or a prefix. 'template' formats the unit
        for "html" or "latex", as _repr_html_ and _repr_latex_ do.
        """
        magnitude, units, exponent, factor = self._display_parts(template)
        pre_super = post_super = ""
        if exponent and template == "latex":
            pre_super, post_super = "^{", "}"
        elif exponent and template == "html":
            pre_super, post_super = "<sup>", "</sup>"
        return Display(magnitude, f"{units}{pre_super}{exponent}{post_super}", factor)

    def _display_parts(self, template: str = "") -> tuple:
        """
        Returns (magnitude, units, exponent, factor): the number shown, the
        unit symbol formatted for 'template', the exponent of the unit (''
        if none) and the factor from the SI value to the magnitude.
        """
        dims = self.dimensions
        factor = self.factor
        val = self.value
        prefix = ""
        prefixed = self.prefixed
        kg_bool = False

        # Access external environment
        env_fact = environment.units_by_factor or dict()
        env_dims = environment.units_by_dimension or dict()

        # Do the expensive vector math method (call once, only)
        power, dims_orig = phf._powers_of_derived(dims, env_dims)

        # Determine if there is a symbol for these dimensions in the environment
        # and if the quantity is eligible to be prefixed
        # mod_factor is either the original factor or the new default factor
        # if a default look-up was triggered
        symbol, prefix_bool, mod_factor = phf._evaluate_dims_and_factor(
            dims_orig, factor, power, env_fact, env_dims
        )
        factor = mod_factor
        # Get the appropriate prefix

        if prefix_bool and prefixed == "unity":
            prefix = ""
            if dims_orig == Dimensions(1, 0, 0, 0, 0, 0, 0):
                kg_bool = True
        elif prefix_bool and prefixed:
            prefix = prefixed
            if dims_orig == Dimensions(1, 0, 0, 0, 0, 0, 0):
                kg_bool = True
        elif prefix_bool and dims_orig == Dimensions(1, 0, 0, 0, 0, 0, 0):
            kg_bool = True
            prefix = phf._auto_prefix(val, power, kg=kg_bool)
        elif prefix_bool:
            prefix = phf._auto_prefix(val, power, kg=kg_bool)

        # Format the exponent (may not be used, though)
        exponent = phf._format_exponent(power, repr_format=template)

        # Format the units
        if not symbol and phf._dims_basis_multiple(dims):
            components = phf._get_unit_components_from_dims(dims)
            units_symbol = phf._get_unit_string(components, repr_format=template)
            units = phf._format_symbol(prefix, units_symbol, repr_format=template)
            exponent = ""
        elif not symbol:
            components = phf._get_unit_components_from_dims(dims)
            units = phf._get_unit_string(components, repr_format=template)
            exponent = ""
        else:
            units = phf._format_symbol(prefix, symbol, repr_format=template)

        # Determine the appropriate display value
        value = val * float(factor)

        if prefix_bool:
            # If the quantity has a "pre-fixed" prefix, it will override
            # the value generated in _auto_prefix_value
            value = phf._auto_prefix_value(val, power, prefix, kg_bool)
            factor = phf._prefix_factor(val, value, power, prefix, kg_bool)

        return value, units, exponent, factor

    def _repr_template_(
        self, template: str = "", format_spec="", inline_math: bool = False
    ) -> str:
        """
        Returns a string that appropriately represents the Physical
        instance. The parameter,'template', allows two optional values:
        'html' and 'latex'. which will only be utilized if the Physical
        exists in the Jupyter/iPython environment.
        If 'inline_math' is True, the returned string is wrapped in '$'
        delimiters (only meaningful for the 'latex' template).
        """
        if not format_spec:
            format_spec = f".{self.precision}f"
        value, units, exponent, _ = self._display_parts(template)

        pre_super = ""
        post_super = ""
        space = " "
        pre_inline = ""
        post_inline = ""

        if template == "latex":
            if inline_math:
                pre_inline = "$"
                post_inline = "$"
            space = r"\ "
            pre_super = "^{"
            post_super = "}"
        elif template == "html":
            space = " "
            pre_super = "<sup>"
            post_super = "</sup>"
        if not exponent:
            pre_super = ""
            post_super = ""

        unit_text = f"{units}{pre_super}{exponent}{post_super}"
        if self.shows_bare_unit(value):
            return f"{pre_inline}{unit_text}{post_inline}"

        formatted_value = f"{value:{format_spec}}"
        if "e" in format_spec.lower():
            formatted_value = phf.format_scientific_notation(
                formatted_value, template=template
            )

        return f"{pre_inline}{formatted_value}{space}{unit_text}{post_inline}"

    def shows_bare_unit(self, magnitude: Optional[float] = None) -> bool:
        """
        True if the instance displays as its unit alone ("kN"): a defined unit
        ('is_unit') shown with the number 1, unless legacy_unit_repr() is on. A
        defined constant (g = 9.81 m/s²), or a unit shown in another unit
        (kN.prefix("unity") is 1000 N), keeps its number.
        """
        if not getattr(self, "is_unit", False) or _legacy_unit_repr:
            return False
        if magnitude is None:
            magnitude = self._display_parts()[0]
        return math.isclose(magnitude, 1, rel_tol=1e-9)

    ### "Magic" Methods ###

    def __float__(self):
        """
        Returns the number displayed: the value in the unit (and prefix) the
        instance is shown in (see .display()). Use .value for the SI value.
        """
        return float(self.display().magnitude)

    def __int__(self):
        return int(float(self))

    def __neg__(self):
        return self * -1

    def __abs__(self):
        if self.value < 0:
            return self * -1
        return self * 1

    def __bool__(self):
        return True

    def __format__(self, format_spec=""):
        template = ""
        inline_math = False
        if format_spec.endswith("L$"):
            template = "latex"
            inline_math = True
            format_spec = format_spec[:-2]
        elif format_spec.endswith("L"):
            template = "latex"
            format_spec = format_spec[:-1]
        elif format_spec.endswith("H"):
            template = "html"
            format_spec = format_spec[:-1]
        return self._repr_template_(
            template=template, format_spec=format_spec, inline_math=inline_math
        )

    def __hash__(self):
        return hash(
            (self.value, self.dimensions, self.factor, self.precision, self.prefixed)
        )

    def __round__(self, n=0):
        return Physical(
            self.value, self.dimensions, self.factor, n, self.prefixed, self.is_unit
        )

    def __contains__(self, other):
        return False

    def __eq__(self, other):
        if _is_array(other):
            return NotImplemented
        if isinstance(other, Real):
            return math.isclose(self.value, other)
        elif type(other) == str:
            return False
        elif isinstance(other, Physical) and self.dimensions == other.dimensions:
            return math.isclose(self.value, other.value)
        else:
            return False

    def __gt__(self, other):
        if _is_array(other):
            return NotImplemented
        if isinstance(other, Real):
            return self.value > other
        elif isinstance(other, Physical) and self.dimensions == other.dimensions:
            return self.value > other.value
        else:
            raise ValueError(
                "Can only compare between Physical instances of equal dimension."
            )

    def __ge__(self, other):
        if _is_array(other):
            return NotImplemented
        if isinstance(other, Real):
            return self.value >= other
        elif isinstance(other, Physical) and self.dimensions == other.dimensions:
            return self.value >= other.value
        else:
            raise ValueError(
                "Can only compare between Physical instances of equal dimension."
            )

    def __lt__(self, other):
        if _is_array(other):
            return NotImplemented
        if isinstance(other, Real):
            return self.value < other
        elif isinstance(other, Physical) and self.dimensions == other.dimensions:
            return self.value < other.value
        else:
            raise ValueError(
                "Can only compare between Physical instances of equal dimension."
            )

    def __le__(self, other):
        if _is_array(other):
            return NotImplemented
        if isinstance(other, Real):
            return self.value <= other
        elif isinstance(other, Physical) and self.dimensions == other.dimensions:
            return self.value <= other.value
        else:
            raise ValueError(
                "Can only compare between Physical instances of equal dimension."
            )

    def __add__(self, other):
        if _is_array(other):
            return NotImplemented
        if other != other:  # Test for nans
            return other
        if isinstance(other, Physical):
            if self.dimensions == other.dimensions:
                try:
                    return Physical(
                        self.value + other.value,
                        self.dimensions,
                        self.factor,
                        self.precision,
                        self.prefixed,
                    )
                except:
                    raise ValueError(
                        f"Cannot add between {self} and {other}: "
                        + ".value attributes are incompatible."
                    )
            else:
                raise ValueError(
                    f"Cannot add between {self} and {other}: "
                    + ".dimensions attributes are incompatible (not equal)"
                )
        else:
            try:
                other = other / float(self.factor)
                return Physical(
                    self.value + other,
                    self.dimensions,
                    self.factor,
                    self.precision,
                    self.prefixed,
                )
            except:
                raise ValueError(
                    f"Cannot add between {self} and {other}: "
                    + ".value attributes are incompatible."
                )

    def __radd__(self, other):
        return self.__add__(other)

    def __iadd__(self, other):
        raise ValueError(
            "Cannot incrementally add Physical instances because they are immutable."
            + " Use 'a = a + b', to make the operation explicit."
        )

    def __sub__(self, other):
        if _is_array(other):
            return NotImplemented
        if other != other:  # Test for nans
            return other
        if isinstance(other, Physical):
            if self.dimensions == other.dimensions:
                try:
                    return Physical(
                        self.value - other.value,
                        self.dimensions,
                        self.factor,
                        self.precision,
                        self.prefixed,
                    )
                except:
                    raise ValueError(f"Cannot subtract between {self} and {other}")
            else:
                raise ValueError(
                    f"Cannot subtract between {self} and {other}:"
                    + ".dimensions attributes are incompatible (not equal)"
                )
        else:
            try:
                other = other / float(self.factor)
                return Physical(
                    self.value - other,
                    self.dimensions,
                    self.factor,
                    self.precision,
                    self.prefixed,
                )
            except:
                raise ValueError(
                    f"Cannot subtract between {self} and {other}: "
                    + ".value attributes are incompatible."
                )

    def __rsub__(self, other):
        if _is_array(other):
            return NotImplemented
        if isinstance(other, Physical):
            return self.__sub__(other)
        else:
            try:
                other = other / float(self.factor)
                return Physical(
                    other - self.value,
                    self.dimensions,
                    self.factor,
                    self.precision,
                    self.prefixed,
                )
            except:
                raise ValueError(
                    f"Cannot subtract between {self} and {other}: "
                    + ".value attributes are incompatible."
                )

    def __isub__(self, other):
        raise ValueError(
            "Cannot incrementally subtract Physical instances because they are immutable."
            + " Use 'a = a - b', to make the operation explicit."
        )

    def __mul__(self, other):
        if _is_array(other):
            return NotImplemented
        if other != other:  # Test for nans
            return other
        elif isinstance(other, Real):
            return Physical(
                self.value * other,
                self.dimensions,
                self.factor,
                self.precision,
                self.prefixed,
            )

        elif isinstance(other, Physical):
            new_dims = vec.add(self.dimensions, other.dimensions)
            new_power, new_dims_orig = phf._powers_of_derived(
                new_dims, environment.units_by_dimension
            )
            new_factor = self.factor * other.factor
            test_factor = phf._get_units_by_factor(
                new_factor, new_dims_orig, environment.units_by_factor, new_power
            )
            # if not test_factor:
            #     print(new_factor)
            #     new_factor = 1
            try:
                new_value = self.value * other.value
            except:
                raise ValueError(
                    f"Cannot multiply between {self} and {other}: "
                    + ".value attributes are incompatible."
                )
            if new_dims == Dimensions(0, 0, 0, 0, 0, 0, 0):
                return new_value
            else:
                return Physical(new_value, new_dims, new_factor, self.precision)
        else:
            try:
                return Physical(
                    self.value * other, self.dimensions, self.factor, self.precision
                )
            except:
                raise ValueError(
                    f"Cannot multiply between {self} and {other}: "
                    + ".value attributes are incompatible."
                )

    def __imul__(self, other):
        raise ValueError(
            "Cannot incrementally multiply Physical instances because they are immutable."
            + " Use 'a = a * b' to make the operation explicit."
        )

    def __rmul__(self, other):
        return self.__mul__(other)

    def __truediv__(self, other):
        if _is_array(other):
            return NotImplemented
        if other != other:  # Test for nans
            return other
        elif isinstance(other, Real):
            return Physical(
                self.value / other,
                self.dimensions,
                self.factor,
                self.precision,
                self.prefixed,
            )
        elif isinstance(other, Physical):
            new_dims = vec.subtract(self.dimensions, other.dimensions)
            new_power, new_dims_orig = phf._powers_of_derived(
                new_dims, environment.units_by_dimension
            )
            new_factor = self.factor / other.factor
            # if not phf._get_units_by_factor(
            #     new_factor, new_dims_orig, environment.units_by_factor, new_power
            # ):
            #     new_factor = 1
            try:
                new_value = self.value / other.value
            except:
                raise ValueError(
                    f"Cannot divide between {self} and {other}: "
                    + ".value attributes are incompatible."
                )
            if new_dims == Dimensions(0, 0, 0, 0, 0, 0, 0):
                return new_value
            else:
                return Physical(new_value, new_dims, new_factor, self.precision)
        else:
            try:
                return Physical(
                    self.value / other, self.dimensions, self.factor, self.precision
                )
            except:
                raise ValueError(
                    f"Cannot divide between {self} and {other}: "
                    + ".value attributes are incompatible."
                )

    def __rtruediv__(self, other):
        if _is_array(other):
            return NotImplemented
        if other != other:  # Test for nans
            return other
        if isinstance(other, Real):
            new_value = other / self.value
            new_dimensions = vec.multiply(self.dimensions, -1)
            new_factor = self.factor**-1  # added new_factor
            return Physical(
                new_value,
                new_dimensions,
                new_factor,  # updated from self.factor to new_factor
                self.precision,
            )
        else:
            try:
                return Physical(
                    other / self.value,
                    vec.multiply(self.dimensions, -1),
                    self.factor**-1,  # updated to ** -1
                    self.precision,
                )
            except:
                raise ValueError(
                    f"Cannot divide between {other} and {self}: "
                    + ".value attributes are incompatible."
                )

    def __itruediv__(self, other):
        raise ValueError(
            "Cannot incrementally divide Physical instances because they are immutable."
            + " Use 'a = a / b' to make the operation explicit."
        )

    def __pow__(self, other):
        if _is_array(other):
            return NotImplemented
        if other != other:  # Test for nans
            return other
        if isinstance(other, Real):
            if isinstance(other, Integral):
                other = int(other)
            new_value = self.value**other
            new_dimensions = vec.multiply(self.dimensions, other)
            new_factor = phf.fraction_pow(self.factor, other)
            if new_dimensions == Dimensions(0, 0, 0, 0, 0, 0, 0):
                return float(new_value * new_factor)
            return Physical(
                new_value, new_dimensions, new_factor, self.precision, self.prefixed
            )
        else:
            raise ValueError(
                "Cannot raise a Physical to the power of \
                                     another Physical -> ({self}**{other})".format(
                    self, other
                )
            )


# The seven SI base units...
_the_si_base_units = {
    "kg": Physical(1, Dimensions(1, 0, 0, 0, 0, 0, 0), 1, is_unit=True),
    "m": Physical(1, Dimensions(0, 1, 0, 0, 0, 0, 0), 1, is_unit=True),
    "s": Physical(1, Dimensions(0, 0, 1, 0, 0, 0, 0), 1, is_unit=True),
    "A": Physical(1, Dimensions(0, 0, 0, 1, 0, 0, 0), 1, is_unit=True),
    "cd": Physical(1, Dimensions(0, 0, 0, 0, 1, 0, 0), 1, is_unit=True),
    "K": Physical(1, Dimensions(0, 0, 0, 0, 0, 1, 0), 1, is_unit=True),
    "mol": Physical(1, Dimensions(0, 0, 0, 0, 0, 0, 1), 1, is_unit=True),
}

environment = Environment(Physical, builtins, _the_si_base_units)
environment._push_vars(_the_si_base_units, sys.modules[__name__])


def parse(text: str, expect=None):
    """
    Returns a Physical (or a float, if dimensionless) parsed from 'text', e.g.
    "350 MPa", "4.5 kN/m", "164e6 mm**4", "5 kip·ft" or "0.9", using the units of
    the active environment. Raises UnitParseError (a ValueError) if 'text' cannot
    be parsed. 'expect', a unit str (e.g. "MPa") or a Physical, raises
    DimensionError if the parsed quantity does not have the same dimensions.
    """
    return environment.parse(text, expect=expect)


def parse_tree(obj, strict: bool = True):
    """
    Returns a copy of 'obj' (e.g. data loaded from YAML or JSON) with every
    quantity str in its nested dicts, lists and tuples parsed with parse(). A
    quantity str is a number, alone or followed by whitespace and unit text
    (e.g. "12", "350 MPa"); strs such as "2026-10-29", "W310x74" or "350MPa" are
    left alone, as are keys and other values. If a quantity str cannot be
    parsed (e.g. "2 storeys"), raises UnitParseError naming its path when
    'strict' is True, otherwise leaves it as a str.
    """
    return environment.parse_tree(obj, strict=strict)


from forallpeople.serialization import (
    json_default,
    json_object_hook,
    dump,
    dumps,
    load,
    loads,
)
