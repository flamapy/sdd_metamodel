from typing import Any, Optional, cast

from flamapy.core.models import VariabilityModel
from flamapy.core.operations import ConfigurationsNumber
from flamapy.metamodels.configuration_metamodel.models.configuration import Configuration
from flamapy.metamodels.sdd_metamodel.models import SDDModel


class SDDConfigurationsNumber(ConfigurationsNumber):
    """Exact number of valid configurations, via SDD model counting.

    Model counting is a polytime query on the compiled SDD, so this is exact and — for models
    whose SDD stays compact — scales to cases where explicit enumeration does not.

    With a partial configuration, it counts the configurations that include it.
    """

    def __init__(self) -> None:
        self._result = 0
        self._partial_configuration: Optional[Configuration] = None

    def set_partial_configuration(self, partial_configuration: Optional[Configuration]) -> None:
        self._partial_configuration = partial_configuration

    def get_configurations_number(self) -> int:
        return self._result

    def get_result(self) -> int:
        return self._result

    def execute(self, model: VariabilityModel) -> 'SDDConfigurationsNumber':
        sdd_model = cast(SDDModel, model)
        root = sdd_model.root
        if self._partial_configuration is not None:
            for literal in self._partial_configuration.literals(sdd_model.variables):
                root = root & sdd_model.manager.literal(literal)
        self._result = global_model_count(sdd_model.manager, root)
        return self


def global_model_count(manager: Any, root: Any) -> int:
    """Exact model count of ``root`` over every variable of ``manager``, as a Python int.

    PySDD's ``global_model_count`` returns the C ``SddModelCount``, an unsigned 64-bit integer
    that silently wraps around above 2^64. This walks the SDD instead: a decision node
    normalised for vtree ``v`` has ``sum(count(prime) * count(sub))`` models over ``vars(v)``,
    where each element is counted over the left or right child of ``v`` and scaled by
    2^(variables of that child the element does not mention).
    """
    counts: dict[int, int] = {}

    def over(node: Any, vtree: Any) -> int:
        """Models of an already counted ``node`` over the variables of ``vtree``."""
        if node.is_false():
            return 0
        if node.is_true():
            return 1 << vtree.var_count()
        return counts[node.id] << (vtree.var_count() - node.vtree().var_count())

    # Iterative post-order walk: real models give SDDs deeper than Python's recursion limit.
    stack = [(root, False)]
    while stack:
        node, expanded = stack.pop()
        if node.is_true() or node.is_false() or node.id in counts:
            continue
        if node.is_literal():
            counts[node.id] = 1
        elif expanded:
            vtree = node.vtree()
            left, right = vtree.left(), vtree.right()
            counts[node.id] = sum(over(prime, left) * over(sub, right)
                                  for prime, sub in node.elements())
        else:
            stack.append((node, True))
            for prime, sub in node.elements():
                stack.append((prime, False))
                stack.append((sub, False))
    return over(root, manager.vtree())
