"""The page where you paste ingredients and see how they are read."""

from dataclasses import dataclass

from flask import Blueprint, render_template
from flask_wtf import FlaskForm
from wtforms import RadioField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, ValidationError

from kitchen.reader import ASK, HEADING, READ, Reading, read_lines
from kitchen.units import METRIC, US
from kitchen.weigh import Weight, weigh, write_amount, write_grams

MOST_LINES = 60
LONGEST_PASTE = 12_000

EXAMPLE = """\
2 onions, finely chopped
3 fat garlic cloves, crushed
1½ cups flour
1 (400 g) tin chopped tomatoes
2-3 carrots
juice of 1 lime
200 ml oat milk
salt to taste"""

bp = Blueprint("reader", __name__)


def check_lines(form, field):
    """Refuse more lines than any one recipe has."""
    count = sum(1 for x in field.data.splitlines() if x.strip())
    if count > MOST_LINES:
        raise ValidationError(
            f"That is {count} lines. The most is {MOST_LINES}."
        )


class IngredientsForm(FlaskForm):
    """The pasted ingredients, and which size of cup they use."""

    lines = TextAreaField(
        "Ingredients, one on each line",
        validators=[
            DataRequired("Paste at least one ingredient."),
            Length(
                max=LONGEST_PASTE,
                message="This is too long for one recipe.",
            ),
            check_lines,
        ],
    )
    system = RadioField(
        "Cups and spoons",
        choices=[
            SelectChoice(METRIC, "Metric (250 ml cup)"),
            SelectChoice(US, "US (237 ml cup)"),
        ],
        default=METRIC,
    )


@dataclass(frozen=True)
class Row:
    """One line of the result, ready to show."""

    reading: Reading
    weight: Weight | None

    @property
    def amount(self):
        """The amount in words, or nothing for "to taste"."""
        if self.reading.amount is None:
            return ""
        return write_amount(self.reading.amount, self.reading.unit)

    @property
    def grams(self):
        """The weight in words, marked when it is an estimate."""
        if not self.weight:
            return ""
        about = "" if self.weight.exact else "about "
        return about + write_grams(self.weight.grams)


@bp.route("/read", methods=["GET", "POST"])
def read():
    """Show the form and, after a paste, what we understood."""
    form = IngredientsForm()
    rows = []
    if form.validate_on_submit():
        rows = [
            Row(r, weigh(r, form.system.data) if r.food else None)
            for r in read_lines(form.lines.data)
        ]
    elif not form.is_submitted():
        form.lines.data = EXAMPLE
    counts = {
        status: sum(1 for row in rows if row.reading.status == status)
        for status in (READ, ASK, HEADING)
    }
    status = 422 if form.errors else 200
    return render_template(
        "reader.html", form=form, rows=rows, counts=counts
    ), status
