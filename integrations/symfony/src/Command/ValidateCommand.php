<?php

namespace LlmLocalizator\Symfony\Command;

use LlmLocalizator\Symfony\Runner;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;

class ValidateCommand extends Command
{
    public function __construct(private Runner $runner)
    {
        parent::__construct('llm:validate');
    }

    protected function configure(): void
    {
        $this->setDescription('Check translations for broken placeholders, plural forms and markup')
            ->addOption('locale', null, InputOption::VALUE_REQUIRED | InputOption::VALUE_IS_ARRAY, 'Only these languages')
            ->addOption('unused', null, InputOption::VALUE_NONE, 'Also list keys no code uses');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        $args = ['validate'];
        foreach ((array) $input->getOption('locale') as $locale) {
            array_push($args, '--locale', (string) $locale);
        }
        if ($input->getOption('unused')) {
            $args[] = '--unused';
        }

        return $this->runner->run($args, $output);
    }
}
