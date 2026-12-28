from decimal import Decimal
from types import SimpleNamespace

from app.services.abc_inputs_allocation import allocate_inputs

D = Decimal
SIX = Decimal("0.000001")


def _line(code, cost):
    return SimpleNamespace(code=code, line_cost=D(cost))


def _result(unit_cost, equipments=(), labor=(), materials=(), fic="0", fit="0"):
    return SimpleNamespace(
        equipment_items=list(equipments),
        labor_items=list(labor),
        material_items=list(materials),
        fic_cost=D(fic),
        fit_cost=D(fit),
        composition_unit_cost=D(unit_cost),
    )


def _node(code, production="1", children=(), reference=None):
    return SimpleNamespace(
        composition=SimpleNamespace(code=code, production=D(production)),
        children=list(children),
        reference_input=reference,
    )


def _tree():
    """Raiz R (material M1 e 2 × a auxiliar A); A com equipamento, mão de
    obra, material e FIC, produção 2."""
    auxiliary = _node("A", production="2", reference=SimpleNamespace(input_group="AX", input_quantity=D("2")))
    root = _node("R", children=[auxiliary])
    # A: 3,333/2 + 1/2 + 0,5 + FIC 0,1 = 2,7665 → oficial 2,77 (round_2).
    auxiliary_result = _result(
        "2.77",
        equipments=[_line("E1", "3.333")],
        labor=[_line("L1", "1")],
        materials=[_line("M1", "0.5")],
        fic="0.1",
    )
    # R: 10,004 + 2 × 2,77 = 15,544 → oficial 15,54.
    root_result = _result("15.54", materials=[_line("M1", "10.004")])
    return [(auxiliary, auxiliary_result), (root, root_result)]


def test_insumos_fic_e_fit_fecham_com_o_custo_unitario_oficial():
    allocation = allocate_inputs(_tree())
    assert allocation.total.quantize(SIX) == D("15.54")
    assert allocation.fic_cost == D("0.2")  # 2 × FIC da auxiliar
    assert allocation.unallocated_cost == 0
    assert set(allocation.shares) == {"E1", "L1", "M1"}


def test_arredondamento_da_auxiliar_fica_nos_insumos_dela():
    calculated = _tree()
    auxiliary, auxiliary_result = calculated[0]
    allocation = allocate_inputs([(auxiliary, auxiliary_result)])
    # +0,0035 da auxiliar, na proporção de 1,6665 / 0,5 / 0,5.
    assert allocation.total.quantize(SIX) == D("2.77")
    assert allocation.shares["E1"] > D("1.6665")
    assert allocation.shares["L1"] > D("0.5")


def test_ocorrencias_repetidas_usam_a_mesma_parcela():
    reference = SimpleNamespace(input_group="TF", input_quantity=D("1"))
    first = _node("A", reference=reference)
    second = _node("A", reference=reference)
    root = _node("R", children=[first, second])
    result_a = _result("1.00", materials=[_line("M1", "1")])
    allocation = allocate_inputs(
        [(first, result_a), (second, result_a), (root, _result("2.00"))]
    )
    assert allocation.shares == {"M1": D("2")}


def test_sem_insumo_com_custo_a_diferenca_fica_sem_alocacao():
    allocation = allocate_inputs([(_node("R"), _result("0.01", fic="0"))])
    assert allocation.unallocated_cost == D("0.01")
    assert allocation.total == D("0.01")
