# cython: language_level=3, freethreading_compatible=True
cimport cython
from libc.limits cimport LLONG_MAX


cpdef long long add_range(long long n):
    cdef long long i
    cdef long long total = 0
    if n < 0:
        raise ValueError("n must be non-negative")
    # Guard against 64-bit signed integer overflow: n * (n + 1) / 2 <= LLONG_MAX
    if n > 3037000499:
        raise OverflowError("sum of 0..n exceeds 64-bit signed integer range")
    with nogil:
        for i in range(n + 1):
            total += i
    return total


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
