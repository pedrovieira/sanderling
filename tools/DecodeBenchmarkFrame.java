import java.awt.image.BufferedImage;
import java.io.BufferedOutputStream;
import java.nio.charset.StandardCharsets;
import javax.imageio.ImageIO;

/** Export diagnostic pixels with the JDK already present on the hosted runner. */
public class DecodeBenchmarkFrame {
    public static void main(String[] args) throws Exception {
        ImageIO.setUseCache(false);
        BufferedImage image = ImageIO.read(System.in);
        if (image == null) {
            throw new IllegalArgumentException("Unrecognized image");
        }
        int width = image.getWidth();
        int height = image.getHeight();
        int[] pixels = new int[width];
        byte[] row = new byte[3 * width];
        BufferedOutputStream output = new BufferedOutputStream(System.out);
        String header = "P6\n" + width + " " + height + "\n255\n";
        output.write(header.getBytes(StandardCharsets.US_ASCII));
        for (int y = 0; y < height; y++) {
            image.getRGB(0, y, width, 1, pixels, 0, width);
            for (int x = 0; x < width; x++) {
                row[3*x] = (byte)(pixels[x] >> 16);
                row[3*x+1] = (byte)(pixels[x] >> 8);
                row[3*x+2] = (byte)pixels[x];
            }
            output.write(row);
        }
        output.flush();
    }
}
