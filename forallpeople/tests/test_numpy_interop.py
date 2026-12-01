import pytest

np = pytest.importorskip("numpy")

import forallpeople as si

si.environment("default")


def _values(array):
    return [
        item.value if isinstance(item, si.Physical) else item for item in array.flat
    ]


@pytest.mark.parametrize("dtype", [int, float, object])
def test_numeric_arrays_support_arithmetic_and_reflected_operations(dtype):
    quantity = 4 * si.m
    values = np.array([1, 2], dtype=dtype)

    for result in (quantity * values, values * quantity):
        assert _values(result) == [4, 8]
        assert all(isinstance(item, si.Physical) for item in result.flat)
    assert _values(quantity / values) == pytest.approx([4, 2])
    assert _values(values / quantity) == pytest.approx([0.25, 0.5])
    for result in (quantity + values, values + quantity):
        assert _values(result) == [5, 6]
    assert _values(quantity - values) == [3, 2]
    assert _values(values - quantity) == [-3, -2]
    powers = quantity ** np.array([1, 2], dtype=dtype)
    assert _values(powers) == [4, 16]
    assert [item.dimensions for item in powers.flat] == [
        si.m.dimensions,
        (si.m**2).dimensions,
    ]

    assert (quantity > values).tolist() == [True, True]
    assert (values < quantity).tolist() == [True, True]
    assert (quantity >= values).tolist() == [True, True]
    assert (values <= quantity).tolist() == [True, True]
    assert (quantity == values).tolist() == [False, False]
    assert (quantity != values).tolist() == [True, True]


def test_object_arrays_of_physical_values_support_arithmetic_and_comparisons():
    quantity = 4 * si.m
    values = np.array([2 * si.m, 3 * si.m], dtype=object)

    for result in (quantity * values, values * quantity):
        assert _values(result) == [8, 12]
        assert all(item.dimensions == (si.m**2).dimensions for item in result.flat)
    first_quotient = quantity / values
    second_quotient = values / quantity
    assert _values(first_quotient) == pytest.approx([2, 4 / 3])
    assert _values(second_quotient) == pytest.approx([0.5, 0.75])
    assert all(type(item) is float for item in first_quotient.flat)
    assert all(type(item) is float for item in second_quotient.flat)
    for result in (quantity + values, values + quantity):
        assert _values(result) == [6, 7]
    left = quantity - values
    right = values - quantity
    assert _values(left) == [2, 1]
    assert _values(left) == [-value for value in _values(right)]
    assert (quantity > values).tolist() == [True, True]
    assert (values < quantity).tolist() == [True, True]
    assert (quantity == values).tolist() == [False, False]
    powers = values ** np.array([1, 2], dtype=object)
    assert _values(powers) == [2, 9]
    assert [item.dimensions for item in powers.flat] == [
        si.m.dimensions,
        (si.m**2).dimensions,
    ]


def test_numpy_scalar_arithmetic_returns_physical_with_float_value():
    quantity = 4 * si.m

    for scalar in (np.float64(2), np.int64(2)):
        for result in (
            quantity * scalar,
            scalar * quantity,
            quantity / scalar,
            scalar / quantity,
            quantity + scalar,
            scalar + quantity,
            quantity - scalar,
            scalar - quantity,
            quantity**scalar,
        ):
            assert isinstance(result, si.Physical)
            assert type(result.value) is float
        assert quantity > scalar
        assert scalar < quantity


def test_zero_dimensional_empty_and_two_dimensional_arrays_keep_shape():
    quantity = 4 * si.m
    scalar_array = np.array(2)
    scalar_result = quantity * scalar_array
    assert scalar_result == 8 * si.m
    assert isinstance(scalar_result, si.Physical)
    assert scalar_array * quantity == scalar_result
    physical_scalar_array = np.array(quantity, dtype=object)
    assert physical_scalar_array * quantity == 16 * si.m**2

    empty_result = quantity + np.array([], dtype=float)
    assert empty_result.shape == (0,)
    assert empty_result.size == 0
    assert (quantity + np.array([], dtype=object)).size == 0

    values = np.array([[1, 2], [3, 4]], dtype=float)
    result = quantity * values
    assert result.shape == values.shape
    assert _values(result) == [4, 8, 12, 16]
    assert (quantity > values).tolist() == [[True, True], [True, False]]

    physical_values = np.array([[si.m, 2 * si.m]], dtype=object)
    assert (quantity + physical_values).shape == (1, 2)
    assert _values(quantity + physical_values) == [5, 6]


def test_dimension_mismatches_keep_scalar_errors_and_lists_stay_unsupported():
    quantity = 4 * si.m
    incompatible = np.array([si.m, si.kg], dtype=object)

    with pytest.raises(ValueError) as array_add_error:
        quantity + incompatible
    with pytest.raises(ValueError) as array_compare_error:
        quantity > incompatible

    with pytest.raises(ValueError) as scalar_add_error:
        quantity + si.kg
    with pytest.raises(ValueError) as scalar_compare_error:
        quantity > si.kg
    assert str(array_add_error.value) == str(scalar_add_error.value)
    assert str(array_compare_error.value) == str(scalar_compare_error.value)

    for operation in (
        lambda: quantity + [1, 2],
        lambda: quantity - [1, 2],
        lambda: quantity * [1, 2],
        lambda: quantity / [1, 2],
    ):
        with pytest.raises(ValueError):
            operation()


def test_array_in_place_operations_work_and_physical_remains_immutable():
    quantity = 4 * si.m
    expected = {
        "add": [5, 6],
        "sub": [-3, -2],
        "mul": [4, 8],
        "truediv": [0.25, 0.5],
    }

    for name, result_values in expected.items():
        values = np.array([1, 2], dtype=object)
        if name == "add":
            values += quantity
        elif name == "sub":
            values -= quantity
        elif name == "mul":
            values *= quantity
        else:
            values /= quantity
        assert _values(values) == pytest.approx(result_values)

    powers = np.array([2 * si.m, 3 * si.m], dtype=object)
    powers **= np.array([1, 2])
    assert _values(powers) == [2, 9]
    assert [item.dimensions for item in powers.flat] == [
        si.m.dimensions,
        (si.m**2).dimensions,
    ]

    for operation in (
        lambda value: value.__iadd__(np.array([1, 2])),
        lambda value: value.__isub__(np.array([1, 2])),
        lambda value: value.__imul__(np.array([1, 2])),
        lambda value: value.__itruediv__(np.array([1, 2])),
    ):
        with pytest.raises(ValueError, match="immutable"):
            operation(quantity)
