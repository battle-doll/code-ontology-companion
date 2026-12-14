import java.math.BigDecimal;
import java.math.RoundingMode;

enum Style { COMPACT, REGULAR, WIDE }

enum Stroke {
    THIN(new BigDecimal("0.50")),
    THICK(new BigDecimal("1.50"));

    private final BigDecimal width;
    Stroke(BigDecimal width) { this.width = width; }
    public BigDecimal width() { return this.width; }
}

public final class Layout {
    private static final BigDecimal UNIT = new BigDecimal("1.00");

    public BigDecimal layoutScale(Style style) {
        BigDecimal scale;
        switch (style) {
            case COMPACT:
                scale = new BigDecimal("0.75");
                break;
            case REGULAR:
                scale = UNIT;
                break;
            default:
                scale = new BigDecimal("1.25");
        }
        return scale;
    }

    public BigDecimal layoutPadding(boolean compact, boolean wide) {
        return compact ? new BigDecimal("2") : wide ? new BigDecimal("6") : new BigDecimal("4");
    }

    public BigDecimal layoutInset(Style style) {
        if (style == Style.COMPACT) return new BigDecimal("3");
        else if (style == Style.REGULAR) return new BigDecimal("6");
        else return new BigDecimal("9");
    }

    public BigDecimal layoutGap(String label) {
        if ("COMPACT".equals(label)) return new BigDecimal("4");
        if (label.equals("REGULAR")) return new BigDecimal("8");
        return new BigDecimal("12");
    }

    public BigDecimal layoutHeight(Style style) {
        return switch (style) {
            case COMPACT -> new BigDecimal("12");
            case REGULAR -> new BigDecimal("18");
            case WIDE -> new BigDecimal("24");
        };
    }

    public double layoutOpacity(Style style) {
        return style != Style.WIDE ? 0.625 : 0.875;
    }

    public BigDecimal layoutWidth(BigDecimal width, boolean compact) {
        BigDecimal scale = compact ? new BigDecimal("0.75") : UNIT;
        return width.multiply(scale).add(new BigDecimal("0.125")).setScale(2, RoundingMode.HALF_UP);
    }

    public BigDecimal layoutStroke(Stroke stroke) {
        return stroke.width().multiply(new BigDecimal("2"));
    }

    public BigDecimal layoutGrid(Style style) {
        switch (style) {
            case COMPACT: return new BigDecimal("8");
            case REGULAR: return new BigDecimal("16");
            default: return new BigDecimal("32");
        }
    }
}
