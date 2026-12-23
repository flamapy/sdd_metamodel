"""Tests for the SDD metamodel: exact counting, satisfiability, core/dead features.

Oracles are computed by brute-forcing the CNF from fm_metamodel's solver-agnostic ClauseSet,
so CI needs no SAT plugin — only flamapy-fm, which is already a declared dependency.
"""
import os
import tempfile
from itertools import product

import pytest

from flamapy.core.exceptions import FlamaException
from flamapy.metamodels.configuration_metamodel.models.configuration import Configuration
from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.fm_metamodel.models import FeatureModel, ClauseSet
from flamapy.metamodels.sdd_metamodel.transformations import FmToSDD
from flamapy.metamodels.sdd_metamodel.operations import (
    SDDConfigurationsNumber,
    SDDSatisfiable,
    SDDCoreFeatures,
    SDDDeadFeatures,
)


def _valid_configs(fm: FeatureModel) -> tuple:
    """(valid configurations as frozensets of selected names, all feature names)."""
    clause_set = ClauseSet.from_feature_model(fm)
    name_of = {vid: name for name, vid in clause_set.variables.items()}
    var_ids = sorted({abs(lit) for clause in clause_set.clauses for lit in clause}
                     | set(clause_set.variables.values()))
    configs = set()
    for bits in product((False, True), repeat=len(var_ids)):
        assignment = dict(zip(var_ids, bits))
        if all(any((lit > 0) == assignment[abs(lit)] for lit in clause)
               for clause in clause_set.clauses):
            configs.add(frozenset(name_of[v] for v in var_ids if assignment[v] and v in name_of))
    return configs, set(clause_set.variables)


def _exact_count(fm: FeatureModel) -> int:
    return len(_valid_configs(fm)[0])


def _core_features(fm: FeatureModel) -> set:
    configs, names = _valid_configs(fm)
    return {name for name in names if configs and all(name in cfg for cfg in configs)}


def _dead_features(fm: FeatureModel) -> set:
    configs, names = _valid_configs(fm)
    return names - (set().union(*configs) if configs else set())

_UVL = """features
    Root {abstract}
        mandatory
            Base
        optional
            A
            B
            C
constraints
    A => B
    A | B
"""

_UNSAT_UVL = """features
    Root {abstract}
        mandatory
            A
constraints
    !A
"""


def _fm(uvl):
    handle, path = tempfile.mkstemp(suffix='.uvl')
    try:
        with os.fdopen(handle, 'w') as file:
            file.write(uvl)
        return UVLReader(path).transform()
    finally:
        os.remove(path)


def test_count_matches_sat_enumeration():
    fm = _fm(_UVL)
    exact = _exact_count(fm)
    sdd = SDDConfigurationsNumber().execute(FmToSDD(fm).transform()).get_result()
    assert sdd == exact


def test_satisfiable():
    assert SDDSatisfiable().execute(FmToSDD(_fm(_UVL)).transform()).get_result() is True


def test_unsatisfiable_model():
    assert SDDSatisfiable().execute(FmToSDD(_fm(_UNSAT_UVL)).transform()).get_result() is False


def test_core_features_match_sat():
    fm = _fm(_UVL)
    expected = _core_features(fm)
    sdd = set(SDDCoreFeatures().execute(FmToSDD(fm).transform()).get_result())
    assert sdd == expected
    assert 'Base' in sdd and 'Root' in sdd  # mandatory chain is core


def test_dead_features_match_sat():
    fm = _fm(_UVL)
    expected = _dead_features(fm)
    sdd = set(SDDDeadFeatures().execute(FmToSDD(fm).transform()).get_result())
    assert sdd == expected  # no dead features in this model


def test_void_model_has_no_core_features():
    fm = _fm(_UNSAT_UVL)
    model = FmToSDD(fm).transform()
    assert SDDCoreFeatures().execute(model).get_result() == []
    assert set(SDDCoreFeatures().execute(model).get_result()) == _core_features(fm)
    assert set(SDDDeadFeatures().execute(model).get_result()) == _dead_features(fm)


_TSEYTIN_UVL = """features
    Root {abstract}
        optional
            A
            B
            C
            D
            E
            F
constraints
    (A & B & C) | (D & E & F) | (B & E & F)
"""


def test_cnf_methods_agree():
    """Tseytin auxiliary variables must not change the count or the core/dead features.

    The constraint is wide enough for 'auto' to choose Tseytin (27 distributive clauses).
    """
    fm = _fm(_TSEYTIN_UVL)
    assert ClauseSet.from_feature_model(fm, cnf_method='auto').auxiliary_variables
    expected = (_exact_count(fm), _core_features(fm), _dead_features(fm))
    for method in ('distributive', 'tseytin', 'auto'):
        model = FmToSDD(fm, cnf_method=method).transform()
        got = (SDDConfigurationsNumber().execute(model).get_result(),
               set(SDDCoreFeatures().execute(model).get_result()),
               set(SDDDeadFeatures().execute(model).get_result()))
        assert got == expected, method


# [1..2] over A, B, C (3 + 3 selections) times D optional: 12 configurations.
_GROUP_UVL = """features
    Root {abstract}
        [1..2]
            A
            B
            C
        optional
            D
"""


def test_group_cardinality():
    fm = _fm(_GROUP_UVL)
    model = FmToSDD(fm).transform()
    assert SDDConfigurationsNumber().execute(model).get_result() == 12
    assert set(SDDCoreFeatures().execute(model).get_result()) == _core_features(fm) == {'Root'}
    assert set(SDDDeadFeatures().execute(model).get_result()) == _dead_features(fm) == set()


def test_count_above_two_to_the_64():
    """PySDD's own count is a C uint64 that wraps around above 2^64 (flamapy/sdd_metamodel#1)."""
    optional = '\n'.join(f'            F{i}' for i in range(70))
    uvl = f"""features
    Root {{abstract}}
        alternative
            X
            Y
            Z
        optional
{optional}
constraints
    F0 => F1
"""
    fm = _fm(uvl)
    expected = 3 * 3 * 2 ** 68  # one of X/Y/Z; 3 of the 4 (F0, F1) pairs; F2..F69 free
    assert SDDConfigurationsNumber().execute(FmToSDD(fm).transform()).get_result() == expected


def test_count_agrees_with_pysdd_below_two_to_the_64():
    for uvl in (_UVL, _TSEYTIN_UVL, _GROUP_UVL):
        model = FmToSDD(_fm(uvl)).transform()
        expected = int(model.manager.global_model_count(model.root))
        assert SDDConfigurationsNumber().execute(model).get_result() == expected


@pytest.mark.parametrize('full', [False, True])
def test_count_from_a_partial_configuration(full):
    fm = _fm(_UVL)
    configs, _ = _valid_configs(fm)
    model = FmToSDD(fm).transform()
    names = [feature.name for feature in fm.get_features()]
    for values in product((None, False, True), repeat=len(names)):
        elements = {name: value for name, value in zip(names, values) if value is not None}
        partial = Configuration(elements)
        partial.set_full(full)
        selected = {name for name, value in elements.items() if value}
        expected = sum(
            selected == config if full else
            all((name in config) == value for name, value in elements.items())
            for config in configs)
        operation = SDDConfigurationsNumber()
        operation.set_partial_configuration(partial)
        assert operation.execute(model).get_result() == expected, elements


def test_an_unknown_feature_in_the_partial_configuration():
    operation = SDDConfigurationsNumber()
    operation.set_partial_configuration(Configuration({'Z': True}))
    with pytest.raises(FlamaException, match='not in the model: Z'):
        operation.execute(FmToSDD(_fm(_UVL)).transform())
