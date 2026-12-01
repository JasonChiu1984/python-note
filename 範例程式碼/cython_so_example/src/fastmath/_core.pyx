# cython: language_level=3, freethreading_compatible=True
cimport cython
from libc.limits cimport LLONG_MAX


cpdef long long add_range(long long n):
    cdef long long a, b
    if n < 0:
        raise ValueError("n must be non-negative")

    # Divide the even factor by two before multiplying.
    # For odd n, n // 2 + 1 also avoids evaluating n + 1 at LLONG_MAX.
    if n % 2 == 0:
        a, b = n // 2, n + 1
    else:
        a, b = n, n // 2 + 1

    if a != 0 and b > LLONG_MAX // a:
        raise OverflowError("sum of 0..n exceeds C long long range")
    return a * b


@cython.boundscheck(False)
@cython.wraparound(False)
cpdef double weighted_sum(const double[:] values, double weight):
    cdef Py_ssize_t i
    cdef Py_ssize_t count = values.shape[0]
    cdef double total = 0.0
    with nogil:
        for i in range(count):
            total += values[i] * weight
    return total
