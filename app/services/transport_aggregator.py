from decimal import Decimal

from app.domain.composition import Composition
from app.domain.composition_tree import CompositionTree
from app.domain.transport_factor import TransportFactor

# Ordem de apresentação dos tipos de via.
VIA_ORDER = {"LN": 0, "RP": 1, "PV": 2, "FO": 3, "FR": 3}


class TransportAggregator:
    """
    Consolida os transportes (LN, RP, PV e FO) de uma CompositionTree.

    Cada nível transporta só o que consome: os seus materiais e os
    produtos das suas atividades auxiliares. Por isso, somar a massa de
    cada ocorrência multiplicada pela quantidade acumulada do nó não
    conta nada duas vezes.

    O resultado é um fator por item transportado × transporte: toneladas
    por unidade da composição raiz.
    """

    def aggregate(
        self,
        tree: CompositionTree,
    ) -> list[TransportFactor]:

        factors: dict[tuple[str, str, str], TransportFactor] = {}
        catalog = self._item_catalog(tree)

        for node in tree.walk():

            composition = node.composition

            for transport in composition.transport_inputs:

                item_code = transport.proprietary_item or ""
                key = (item_code, transport.input_group, transport.code)

                factor = factors.get(key)

                if factor is None:
                    description, unit, group = self._describe(
                        item_code,
                        composition,
                        catalog,
                    )
                    factor = TransportFactor(
                        item_code=item_code,
                        item_description=description,
                        item_unit=unit,
                        item_group=group,
                        via=(
                            "FO"
                            if transport.input_group == "FR"
                            else transport.input_group
                        ),
                        transport_code=transport.code,
                        transport_description=transport.description,
                        transport_unit=transport.unit,
                        factor=Decimal("0"),
                    )
                    factors[key] = factor

                factor.add(
                    transport.input_quantity
                    * node.accumulated_quantity
                )

        return sorted(
            factors.values(),
            key=lambda item: (
                item.item_code,
                VIA_ORDER.get(item.via, 9),
                item.transport_code,
            ),
        )

    @staticmethod
    def _item_catalog(
        tree: CompositionTree,
    ) -> dict[str, tuple[str, str, str]]:
        """Descrição, unidade e grupo de cada material e auxiliar."""

        catalog: dict[str, tuple[str, str, str]] = {}

        for node in tree.walk():
            for item in (
                node.composition.materials
                + node.composition.activities
            ):
                catalog.setdefault(
                    item.code,
                    (item.description, item.unit, item.input_group),
                )

        return catalog

    @staticmethod
    def _describe(
        item_code: str,
        composition: Composition,
        catalog: dict[str, tuple[str, str, str]],
    ) -> tuple[str, str, str | None]:
        """
        Prefere o item da própria composição (material ou auxiliar);
        se ela não o tiver, procura no resto da árvore.
        """

        for item in composition.materials + composition.activities:
            if item.code == item_code:
                return item.description, item.unit, item.input_group

        if item_code in catalog:
            return catalog[item_code]

        return "", "", None
