<?php
declare(strict_types=1);

function begruessung(string $name): string {
    return "Hallo, {$name}!";
}

$werte = [1, 2, 3, 4];
$gerade = array_filter($werte, fn(int $wert): bool => $wert % 2 === 0);
echo begruessung('Welt');
