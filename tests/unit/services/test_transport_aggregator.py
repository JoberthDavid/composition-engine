from decimal import Decimal

from app.domain.composition import Composition
from app.domain.composition_input import CompositionInput
from app.domain.composition_node import CompositionNode
from app.domain.composition_tree import CompositionTree
from app.services.transport_aggregator import TransportAggregator


def _input(code, group, quantity, proprietary_item=None, description=None, unit="t"):
    return CompositionInput(
        id=hash((code, group, proprietary_item)) % 100000,
        input_group=group,
        generic_item=code,
        generic_description=description or f"Item {code}",
        unit=unit,
        input_quantity=Decimal(quantity),
        proprietary_item=proprietary_item,
    )


def _composition(code, materials=(), activities=(), transports=(), production="1"):
    return Composition(
        id=1,
        composition_group="CC",
        generic_item=code,
        generic_description=f"Composição {code}",
        unit="m³",
        fic=Decimal("0"),
        production=Decimal(production),
        equipments=[],
        workmen=[],
        materials=list(materials),
        activities=list(activities),
        transports=list(transports),
    )


def _child(parent, composition, reference):
    node = CompositionNode(
        composition=composition,
        reference_input=reference,
        parent=parent,
    )
    parent.add_child(node)
    return node


def _by_key(factors):
    return {(f.item_code, f.via, f.transport_code): f for f in factors}


def test_soma_os_transportes_de_todos_os_niveis_pela_quantidade_acumulada():
    """
    Raiz consome 0,5 m³ de areia (0,75 t) e 2 un da auxiliar AUX;
    AUX consome 0,4 m³ de areia (0,6 t) e é ela mesma transportada.
    Fator da areia = 0,75 + 2 × 0,6 = 1,95 t por unidade da raiz.
    """
    areia = _input("M0082", "MA", "0.5", description="Areia", unit="m³")
    aux_ref = _input("AUX", "AX", "2", description="Concreto", unit="m³")
    root = CompositionNode(
        composition=_composition(
            "ROOT",
            materials=[areia],
            activities=[aux_ref],
            transports=[
                _input("TF1", "TF", "0.75", "M0082"),
                _input("T-LN", "LN", "0.75", "M0082"),
                _input("T-PV", "PV", "0.75", "M0082"),
                _input("T-PV", "PV", "4.8", "AUX"),
            ],
        )
    )
    _child(
        root,
        _composition(
            "AUX",
            materials=[_input("M0082", "MA", "0.4", description="Areia", unit="m³")],
            transports=[
                _input("T-LN", "LN", "0.6", "M0082"),
                _input("T-PV", "PV", "0.6", "M0082"),
            ],
            production="10",
        ),
        aux_ref,
    )

    factors = _by_key(TransportAggregator().aggregate(CompositionTree(root)))

    assert set(factors) == {
        ("M0082", "LN", "T-LN"),
        ("M0082", "PV", "T-PV"),
        ("AUX", "PV", "T-PV"),
    }
    areia_pv = factors[("M0082", "PV", "T-PV")]
    assert areia_pv.factor == Decimal("1.95")
    assert areia_pv.occurrences == 2
    assert (areia_pv.item_description, areia_pv.item_unit, areia_pv.item_group) == (
        "Areia",
        "m³",
        "MA",
    )
    assert factors[("M0082", "LN", "T-LN")].factor == Decimal("1.95")

    produto = factors[("AUX", "PV", "T-PV")]
    assert produto.factor == Decimal("4.8")
    assert (produto.item_description, produto.item_group) == ("Concreto", "AX")


def test_tempo_fixo_nao_entra_e_ferroviario_fo_e_fr_sao_o_mesmo_tipo_de_via():
    root = CompositionNode(
        composition=_composition(
            "ROOT",
            materials=[_input("M2251", "MA", "1", description="AMV", unit="un")],
            transports=[
                _input("TF1", "TF", "3", "M2251"),
                _input("T-FO", "FO", "3", "M2251"),
                _input("T-FR", "FR", "1", "M2251"),
            ],
        )
    )

    factors = TransportAggregator().aggregate(CompositionTree(root))

    assert [(f.via, f.transport_code, f.factor) for f in factors] == [
        ("FO", "T-FO", Decimal("3")),
        ("FO", "T-FR", Decimal("1")),
    ]


def test_item_que_nao_esta_na_composicao_usa_a_descricao_de_outro_nivel_ou_fica_em_branco():
    aux_ref = _input("AUX", "AX", "1")
    root = CompositionNode(
        composition=_composition(
            "ROOT",
            activities=[aux_ref],
            transports=[
                _input("T-LN", "LN", "1", "M9000"),
                _input("T-LN", "LN", "1", "M9999"),
            ],
        )
    )
    _child(
        root,
        _composition(
            "AUX",
            materials=[_input("M9000", "MA", "1", description="Brita", unit="m³")],
        ),
        aux_ref,
    )

    factors = _by_key(TransportAggregator().aggregate(CompositionTree(root)))

    assert factors[("M9000", "LN", "T-LN")].item_description == "Brita"
    sem_cadastro = factors[("M9999", "LN", "T-LN")]
    assert (sem_cadastro.item_description, sem_cadastro.item_group) == ("", None)


def test_composicao_sem_transporte_devolve_lista_vazia():
    root = CompositionNode(composition=_composition("ROOT"))

    assert TransportAggregator().aggregate(CompositionTree(root)) == []
